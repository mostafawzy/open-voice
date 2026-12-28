"""Section-aware resume/JD chunker with verifiable metric and skill extraction."""

from __future__ import annotations

import re

from .schemas import DocumentChunk, DocumentKind

KNOWN_SKILLS: tuple[str, ...] = (
    "python",
    "fastapi",
    "langgraph",
    "langchain",
    "pydantic",
    "rag",
    "llm",
    "agents",
    "mcp",
    "pytorch",
    "tensorflow",
    "transformers",
    "whisper",
    "webrtc",
    "websockets",
    "sqlite",
    "postgresql",
    "pgvector",
    "qdrant",
    "redis",
    "docker",
    "kubernetes",
    "ci/cd",
    "github actions",
    "opentelemetry",
    "evals",
    "sql",
    "typescript",
    "javascript",
    "aws",
    "gcp",
    "microservices",
    "fine-tuning",
    "embeddings",
    "bm25",
)

HEADING_LINE_RE = re.compile(
    r"^(?:#{1,4}\s+(.+)|([A-Z][A-Z0-9 /&+-]{2,40}):?\s*)$"
)

METRIC_CLAUSE_RE = re.compile(
    r"[^.!?\n]*?(?:\b\d+(?:\.\d+)?\s*(?:%|x|ms|s|k|m|users|requests|engineers|students|lessons|days|hours)\b|\$\d+(?:[.,]\d+)?[kKmM]?)[^.!?\n]*",
    re.IGNORECASE,
)


def extract_skills(text: str) -> list[str]:
    low = text.lower()
    found: list[str] = []
    for skill in KNOWN_SKILLS:
        pat = rf"(?<![a-z0-9]){re.escape(skill)}(?![a-z0-9])"
        if re.search(pat, low):
            found.append(skill)
    return found


def extract_verifiable_facts(text: str) -> list[str]:
    facts: list[str] = []
    seen: set[str] = set()
    for match in METRIC_CLAUSE_RE.finditer(text):
        clause = re.sub(r"^[\s\-*•]+", "", match.group(0)).strip()
        if 10 <= len(clause) <= 180 and clause.lower() not in seen:
            seen.add(clause.lower())
            facts.append(clause)
    return facts[:5]


def chunk_career_document(
    text: str,
    *,
    doc_id: str,
    learner_id: str,
    doc_kind: DocumentKind,
    max_chars: int = 380,
    overlap_chars: int = 60,
) -> tuple[list[DocumentChunk], list[str]]:
    """Split a CV, Job Description, or project note into section-tagged chunks with extracted facts/skills."""
    lines = [ln.rstrip() for ln in text.splitlines()]
    sections: list[tuple[str, list[str]]] = []
    current_section = "Overview"
    current_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        m = HEADING_LINE_RE.match(stripped)
        if m and len(stripped.split()) <= 7:
            if current_lines:
                sections.append((current_section, current_lines))
                current_lines = []
            current_section = (m.group(1) or m.group(2) or "Section").strip().rstrip(":")
        else:
            current_lines.append(stripped)

    if current_lines:
        sections.append((current_section, current_lines))

    chunks: list[DocumentChunk] = []
    all_skills: set[str] = set()
    chunk_idx = 0

    for sec_title, sec_lines in sections:
        buf = ""
        for ln in sec_lines:
            candidate = f"{buf}\n{ln}".strip() if buf else ln
            if len(candidate) <= max_chars:
                buf = candidate
                continue

            if buf:
                chunk_idx += 1
                c_skills = extract_skills(buf)
                all_skills.update(c_skills)
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{doc_id}-c{chunk_idx}",
                        doc_id=doc_id,
                        learner_id=learner_id,
                        doc_kind=doc_kind,
                        section_title=sec_title,
                        content=buf,
                        extracted_facts=extract_verifiable_facts(buf),
                        extracted_skills=c_skills,
                    )
                )
                tail = buf[-overlap_chars:].strip() if overlap_chars > 0 else ""
                buf = f"{tail}\n{ln}".strip() if tail else ln
            else:
                # Single very long paragraph: slice cleanly at max_chars boundaries
                start = 0
                while start < len(ln):
                    piece = ln[start : start + max_chars].strip()
                    if piece:
                        chunk_idx += 1
                        c_skills = extract_skills(piece)
                        all_skills.update(c_skills)
                        chunks.append(
                            DocumentChunk(
                                chunk_id=f"{doc_id}-c{chunk_idx}",
                                doc_id=doc_id,
                                learner_id=learner_id,
                                doc_kind=doc_kind,
                                section_title=sec_title,
                                content=piece,
                                extracted_facts=extract_verifiable_facts(piece),
                                extracted_skills=c_skills,
                            )
                        )
                    start += max(1, max_chars - overlap_chars)
                buf = ""

        if buf:
            chunk_idx += 1
            c_skills = extract_skills(buf)
            all_skills.update(c_skills)
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{doc_id}-c{chunk_idx}",
                    doc_id=doc_id,
                    learner_id=learner_id,
                    doc_kind=doc_kind,
                    section_title=sec_title,
                    content=buf,
                    extracted_facts=extract_verifiable_facts(buf),
                    extracted_skills=c_skills,
                )
            )

    return chunks, sorted(all_skills)
