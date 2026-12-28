"""Agentic Career RAG engine: query rewriting, hybrid BM25+Vector RRF retrieval, interview synthesis, and faithfulness verification."""

from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path

import aiosqlite

from open_voice.llm.router import LLMRouter
from open_voice.memory.embeddings import EmbeddingProvider, LocalHashedEmbedder, cosine_similarity
from open_voice.observability.telemetry import get_tracer

from .chunker import chunk_career_document, extract_skills
from .schemas import (
    CareerDocument,
    DocumentChunk,
    DocumentKind,
    GroundedAnswerVerification,
    GroundedInterviewDrill,
    RetrievalMode,
    RetrievedChunk,
    RewrittenQuery,
)

FTS_WORD_RE = re.compile(r"[a-zA-Z0-9]+")
NUMBER_TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")

INTENT_EXPANSIONS: dict[str, list[str]] = {
    "latency": ["p95", "p50", "streaming", "performance", "ms", "ttft", "optimization"],
    "agent": ["langgraph", "multi-agent", "orchestration", "tool", "mcp", "workflow"],
    "rag": ["retrieval", "bm25", "vector", "embeddings", "rrf", "faithfulness", "search"],
    "voice": ["speech", "vad", "webrtc", "websockets", "stt", "tts", "audio"],
    "eval": ["evaluation", "benchmark", "calibration", "metrics", "pytest", "ci/cd"],
    "scale": ["production", "docker", "fastapi", "throughput", "reliability", "users"],
    "team": ["led", "collaborated", "mentored", "delivered", "stakeholders", "deadline"],
}


def _fts_or_query(tokens: list[str]) -> str:
    cleaned = [re.sub(r"[^a-zA-Z0-9]", "", t).lower() for t in tokens]
    unique = list(dict.fromkeys(t for t in cleaned if len(t) >= 2))
    if not unique:
        return ""
    return " OR ".join(f'"{t}"' for t in unique[:18])


class CareerRAGEngine:
    """SQLite FTS5 + dense vector RRF Career RAG engine for grounded mock interviews."""

    def __init__(
        self,
        *,
        db_path: Path | str = Path("data/open_voice.db"),
        embedder: EmbeddingProvider | None = None,
        router: LLMRouter | None = None,
    ) -> None:
        self.db_path = str(db_path)
        self.embedder: EmbeddingProvider = embedder or LocalHashedEmbedder()
        self.router = router
        self._conn: aiosqlite.Connection | None = None
        self._owns_conn = False

    async def init(self, conn: aiosqlite.Connection | None = None) -> None:
        if conn is not None:
            self._conn = conn
            self._owns_conn = False
        else:
            if self.db_path != ":memory:":
                Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = await aiosqlite.connect(self.db_path)
            self._owns_conn = True
            await self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS career_documents (
                doc_id TEXT PRIMARY KEY,
                learner_id TEXT NOT NULL,
                doc_kind TEXT NOT NULL,
                title TEXT NOT NULL,
                raw_content TEXT NOT NULL,
                chunk_count INTEGER NOT NULL,
                extracted_skills_json TEXT NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS career_chunks (
                chunk_id TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL,
                learner_id TEXT NOT NULL,
                doc_kind TEXT NOT NULL,
                section_title TEXT NOT NULL,
                content TEXT NOT NULL,
                extracted_facts_json TEXT NOT NULL,
                extracted_skills_json TEXT NOT NULL,
                embedding_json TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS career_chunks_fts USING fts5(
                chunk_id UNINDEXED,
                learner_id UNINDEXED,
                doc_kind UNINDEXED,
                section_title,
                content
            );
            """
        )
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None and self._owns_conn:
            await self._conn.close()
        self._conn = None

    @property
    def connection(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("CareerRAGEngine.init() must be called before use.")
        return self._conn

    async def ingest_document(
        self,
        *,
        learner_id: str,
        doc_kind: DocumentKind,
        title: str,
        content: str,
    ) -> CareerDocument:
        conn = self.connection
        doc_id = f"doc-{doc_kind[:3]}-{uuid.uuid4().hex[:8]}"
        now = time.time()
        chunks, all_skills = chunk_career_document(
            content,
            doc_id=doc_id,
            learner_id=learner_id,
            doc_kind=doc_kind,
        )

        await conn.execute(
            """
            INSERT INTO career_documents (
                doc_id, learner_id, doc_kind, title, raw_content,
                chunk_count, extracted_skills_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc_id,
                learner_id,
                doc_kind,
                title,
                content,
                len(chunks),
                json.dumps(all_skills),
                now,
            ),
        )

        for ch in chunks:
            emb = self.embedder.embed(f"{ch.section_title} {ch.content}")
            await conn.execute(
                """
                INSERT INTO career_chunks (
                    chunk_id, doc_id, learner_id, doc_kind, section_title,
                    content, extracted_facts_json, extracted_skills_json, embedding_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ch.chunk_id,
                    ch.doc_id,
                    ch.learner_id,
                    ch.doc_kind,
                    ch.section_title,
                    ch.content,
                    json.dumps(ch.extracted_facts, ensure_ascii=False),
                    json.dumps(ch.extracted_skills),
                    json.dumps(emb),
                ),
            )
            await conn.execute(
                """
                INSERT INTO career_chunks_fts (chunk_id, learner_id, doc_kind, section_title, content)
                VALUES (?, ?, ?, ?, ?)
                """,
                (ch.chunk_id, ch.learner_id, ch.doc_kind, ch.section_title, ch.content),
            )
        await conn.commit()
        return CareerDocument(
            doc_id=doc_id,
            learner_id=learner_id,
            doc_kind=doc_kind,
            title=title,
            chunk_count=len(chunks),
            extracted_skills=all_skills,
            created_at=now,
        )

    async def list_documents(self, learner_id: str) -> list[CareerDocument]:
        conn = self.connection
        cur = await conn.execute(
            "SELECT * FROM career_documents WHERE learner_id = ? ORDER BY created_at DESC",
            (learner_id,),
        )
        rows = await cur.fetchall()
        return [
            CareerDocument(
                doc_id=r["doc_id"],
                learner_id=r["learner_id"],
                doc_kind=r["doc_kind"],
                title=r["title"],
                chunk_count=int(r["chunk_count"]),
                extracted_skills=json.loads(r["extracted_skills_json"]),
                created_at=float(r["created_at"]),
            )
            for r in rows
        ]

    async def delete_document(self, learner_id: str, doc_id: str) -> bool:
        conn = self.connection
        cur = await conn.execute(
            "SELECT doc_id FROM career_documents WHERE learner_id = ? AND doc_id = ?",
            (learner_id, doc_id),
        )
        if await cur.fetchone() is None:
            return False
        chunk_cur = await conn.execute(
            "SELECT chunk_id FROM career_chunks WHERE doc_id = ?",
            (doc_id,),
        )
        chunk_ids = [r["chunk_id"] for r in await chunk_cur.fetchall()]
        for cid in chunk_ids:
            await conn.execute("DELETE FROM career_chunks_fts WHERE chunk_id = ?", (cid,))
        await conn.execute("DELETE FROM career_chunks WHERE doc_id = ?", (doc_id,))
        await conn.execute("DELETE FROM career_documents WHERE doc_id = ?", (doc_id,))
        await conn.commit()
        return True

    def rewrite_query(
        self, query: str, *, target_skills: list[str] | None = None
    ) -> RewrittenQuery:
        """Agentic query decomposition & domain expansion for higher Recall@K on technical resumes."""
        base_words = FTS_WORD_RE.findall(query.lower())
        expanded: list[str] = list(dict.fromkeys(w for w in base_words if len(w) >= 3))

        for intent_key, synonyms in INTENT_EXPANSIONS.items():
            if any(intent_key in w for w in base_words):
                for syn in synonyms:
                    if syn not in expanded:
                        expanded.append(syn)

        for skill in target_skills or []:
            for tok in FTS_WORD_RE.findall(skill.lower()):
                if tok not in expanded:
                    expanded.append(tok)

        sub_queries = [query.strip()]
        if target_skills:
            sub_queries.append(f"Projects and measurable impact using {', '.join(target_skills[:4])}")
        if len(expanded) > len(base_words):
            extra = " ".join(expanded[:10])
            sub_queries.append(extra)

        return RewrittenQuery(
            original_query=query,
            sub_queries=sub_queries,
            expanded_keywords=expanded[:18],
        )

    def _row_to_chunk(self, row: aiosqlite.Row) -> tuple[DocumentChunk, list[float]]:
        chunk = DocumentChunk(
            chunk_id=row["chunk_id"],
            doc_id=row["doc_id"],
            learner_id=row["learner_id"],
            doc_kind=row["doc_kind"],
            section_title=row["section_title"],
            content=row["content"],
            extracted_facts=json.loads(row["extracted_facts_json"]),
            extracted_skills=json.loads(row["extracted_skills_json"]),
        )
        return chunk, json.loads(row["embedding_json"])

    async def retrieve(
        self,
        learner_id: str,
        query: str,
        *,
        top_k: int = 4,
        doc_kind: DocumentKind | None = None,
        mode: RetrievalMode = "hybrid",
        target_skills: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        """Retrieve relevant career chunks via BM25, dense vector cosine, or Hybrid RRF."""
        tracer = get_tracer("open_voice.rag")
        with tracer.start_as_current_span("rag.retrieve") as span:
            span.set_attribute("rag.mode", mode)
            span.set_attribute("rag.top_k", top_k)

            conn = self.connection
            if doc_kind:
                cur = await conn.execute(
                    "SELECT * FROM career_chunks WHERE learner_id = ? AND doc_kind = ?",
                    (learner_id, doc_kind),
                )
            else:
                cur = await conn.execute(
                    "SELECT * FROM career_chunks WHERE learner_id = ?",
                    (learner_id,),
                )
            rows = await cur.fetchall()
            if not rows:
                return []

            chunk_map: dict[str, tuple[DocumentChunk, list[float]]] = {}
            for r in rows:
                ch, vec = self._row_to_chunk(r)
                chunk_map[ch.chunk_id] = (ch, vec)

            rewritten = self.rewrite_query(query, target_skills=target_skills)

            # 1. BM25 lexical ranking via SQLite FTS5
            bm25_ranks: dict[str, int] = {}
            if mode in ("hybrid", "bm25"):
                fts_expr = _fts_or_query(rewritten.expanded_keywords)
                if fts_expr:
                    try:
                        fts_cur = await conn.execute(
                            """
                            SELECT chunk_id, bm25(career_chunks_fts) AS rank_score
                            FROM career_chunks_fts
                            WHERE learner_id = ? AND career_chunks_fts MATCH ?
                            ORDER BY rank_score
                            LIMIT 40
                            """,
                            (learner_id, fts_expr),
                        )
                        rank_counter = 0
                        for f_row in await fts_cur.fetchall():
                            cid = f_row["chunk_id"]
                            if cid in chunk_map:
                                rank_counter += 1
                                bm25_ranks[cid] = rank_counter
                    except aiosqlite.Error:
                        pass

            # 2. Dense vector cosine similarity over rewritten query text
            vec_ranks: dict[str, int] = {}
            vec_sims: dict[str, float] = {}
            if mode in ("hybrid", "vector"):
                dense_query_text = " ".join(rewritten.sub_queries)
                q_vec = self.embedder.embed(dense_query_text)
                scored = [
                    (cid, cosine_similarity(q_vec, vec))
                    for cid, (_, vec) in chunk_map.items()
                ]
                scored.sort(key=lambda item: item[1], reverse=True)
                for idx, (cid, sim) in enumerate(scored[:40], start=1):
                    vec_ranks[cid] = idx
                    vec_sims[cid] = sim

            # 3. Score & fuse
            k = 60
            results: list[RetrievedChunk] = []
            if mode == "bm25":
                candidate_ids = set(bm25_ranks) or set(list(chunk_map.keys())[:top_k])
                for cid in candidate_ids:
                    b_rank = bm25_ranks.get(cid)
                    score = (1.0 / (k + b_rank)) if b_rank else 0.0
                    results.append(
                        RetrievedChunk(
                            chunk=chunk_map[cid][0],
                            score=round(score, 6),
                            bm25_rank=b_rank,
                            vector_rank=None,
                            cosine_similarity=0.0,
                        )
                    )
            elif mode == "vector":
                for cid, v_rank in vec_ranks.items():
                    sim = vec_sims.get(cid, 0.0)
                    results.append(
                        RetrievedChunk(
                            chunk=chunk_map[cid][0],
                            score=round(sim, 6),
                            bm25_rank=None,
                            vector_rank=v_rank,
                            cosine_similarity=round(sim, 4),
                        )
                    )
            else:
                candidate_ids = set(bm25_ranks) | set(vec_ranks)
                for cid in candidate_ids:
                    b_rank = bm25_ranks.get(cid)
                    v_rank = vec_ranks.get(cid)
                    rrf = (1.0 / (k + b_rank) if b_rank else 0.0) + (
                        1.0 / (k + v_rank) if v_rank else 0.0
                    )
                    results.append(
                        RetrievedChunk(
                            chunk=chunk_map[cid][0],
                            score=round(rrf, 6),
                            bm25_rank=b_rank,
                            vector_rank=v_rank,
                            cosine_similarity=round(vec_sims.get(cid, 0.0), 4),
                        )
                    )

            results.sort(key=lambda r: (r.score, r.cosine_similarity), reverse=True)
            return results[:top_k]

    async def prepare_interview_drill(
        self,
        learner_id: str,
        *,
        focus_topic: str = "",
        locale: str = "en",
    ) -> GroundedInterviewDrill:
        """Synthesize a personalized STAR/technical mock interview drill grounded in CV x JD overlap."""
        jd_hits = await self.retrieve(
            learner_id,
            focus_topic or "requirements responsibilities skills experience llm agentic python",
            top_k=3,
            doc_kind="job_description",
        )
        jd_skills: list[str] = []
        for hit in jd_hits:
            for sk in hit.chunk.extracted_skills:
                if sk not in jd_skills:
                    jd_skills.append(sk)

        cv_query = focus_topic or (" ".join(jd_skills[:6]) if jd_skills else "projects built impact latency architecture")
        cv_hits = await self.retrieve(
            learner_id,
            cv_query,
            top_k=3,
            doc_kind="cv",
            target_skills=jd_skills,
        )
        if not cv_hits:
            cv_hits = await self.retrieve(learner_id, cv_query, top_k=3, target_skills=jd_skills)

        cited_ids = [h.chunk.chunk_id for h in cv_hits]
        cv_facts: list[str] = []
        cv_skills: list[str] = []
        for h in cv_hits:
            for f in h.chunk.extracted_facts:
                if f not in cv_facts:
                    cv_facts.append(f)
            for s in h.chunk.extracted_skills:
                if s not in cv_skills:
                    cv_skills.append(s)

        target_skills = jd_skills[:5] if jd_skills else cv_skills[:5]
        skill_phrase = ", ".join(target_skills[:3]) if target_skills else "your recent engineering work"
        top_section = cv_hits[0].chunk.section_title if cv_hits else "your CV"

        if cv_hits:
            snippet = cv_hits[0].chunk.content.splitlines()[0][:110].strip(" -•*")
            question = (
                f"In {top_section}, you mentioned '{snippet}'. Walk me through your personal contribution "
                f"using {skill_phrase}, why you chose that architecture, and the measurable impact it delivered."
            )
            follow_up = (
                "If a nontechnical product manager challenged the trade-off or latency/cost of that approach, "
                "how would you defend your decision?"
            )
        else:
            question = (
                "Tell me about an AI or software project you built recently. What did you personally design, "
                "and how did you measure whether it worked?"
            )
            follow_up = "What would you change first if traffic increased 10x?"

        masri_hint = (
            "استخدم طريقة STAR: ابدأ بـ 'I architected / I built...' واذكر رقم حقيقي من السي ڤي بتاعك يثبت النتيجة."
        )

        return GroundedInterviewDrill(
            drill_id=f"drill-{uuid.uuid4().hex[:8]}",
            title=f"Grounded STAR Drill · {skill_phrase.title()}",
            question=question,
            follow_up_probe=follow_up,
            target_jd_skills=target_skills,
            cited_cv_chunk_ids=cited_ids,
            suggested_cv_facts=cv_facts[:3],
            masri_coaching_hint=masri_hint,
        )

    async def verify_grounded_answer(
        self,
        learner_id: str,
        *,
        question: str,
        answer: str,
        locale: str = "en",
    ) -> GroundedAnswerVerification:
        """Audit a learner's interview answer against retrieved CV facts and target JD skills."""
        jd_hits = await self.retrieve(
            learner_id, f"{question} {answer}", top_k=3, doc_kind="job_description"
        )
        jd_skills: list[str] = []
        for h in jd_hits:
            for s in h.chunk.extracted_skills:
                if s not in jd_skills:
                    jd_skills.append(s)

        cv_hits = await self.retrieve(
            learner_id,
            f"{question} {answer}",
            top_k=4,
            doc_kind="cv",
            target_skills=jd_skills,
        )
        if not cv_hits:
            cv_hits = await self.retrieve(learner_id, f"{question} {answer}", top_k=4)

        answer_low = answer.lower()
        answer_tokens = set(FTS_WORD_RE.findall(answer_low))
        answer_skills = set(extract_skills(answer))

        # Check JD skill coverage
        if not jd_skills:
            for h in cv_hits:
                for s in h.chunk.extracted_skills:
                    if s not in jd_skills:
                        jd_skills.append(s)
        matched_skills = [s for s in jd_skills if s in answer_skills or s in answer_low]
        missing_skills = [s for s in jd_skills if s not in matched_skills][:4]

        # Check CV fact usage & numeric faithfulness
        all_cv_text = " ".join(h.chunk.content for h in cv_hits)
        cv_numbers = set(NUMBER_TOKEN_RE.findall(all_cv_text))
        answer_numbers = NUMBER_TOKEN_RE.findall(answer)

        ungrounded_numbers = [
            num
            for num in answer_numbers
            if cv_hits and num not in cv_numbers and num not in {"1", "2", "3"}
        ]

        cited_facts: list[str] = []
        missed_facts: list[str] = []
        for h in cv_hits:
            for fact in h.chunk.extracted_facts:
                fact_tokens = {w for w in FTS_WORD_RE.findall(fact.lower()) if len(w) >= 3}
                fact_nums = set(NUMBER_TOKEN_RE.findall(fact))
                overlap_ratio = len(fact_tokens & answer_tokens) / max(1, len(fact_tokens))
                num_hit = bool(fact_nums and (fact_nums & set(answer_numbers)))
                if num_hit or overlap_ratio >= 0.45:
                    if fact not in cited_facts:
                        cited_facts.append(fact)
                else:
                    if fact not in missed_facts:
                        missed_facts.append(fact)

        quantified_used = bool(answer_numbers and not ungrounded_numbers) or bool(cited_facts)

        # Compute faithfulness score (grounded in CV tokens/facts, penalized for ungrounded numbers)
        if not cv_hits:
            faithfulness = 0.75 if len(answer_tokens) >= 8 else 0.50
        else:
            cv_vocab = {w for w in FTS_WORD_RE.findall(all_cv_text.lower()) if len(w) >= 4}
            content_ans = {w for w in answer_tokens if len(w) >= 4}
            lexical_grounding = len(content_ans & cv_vocab) / max(1, min(12, len(content_ans)))
            fact_bonus = 0.22 if cited_facts else 0.0
            hallucination_penalty = 0.22 * len(ungrounded_numbers)
            faithfulness = round(
                max(0.20, min(1.0, 0.48 + 0.35 * min(1.0, lexical_grounding) + fact_bonus - hallucination_penalty)),
                2,
            )

        if jd_skills:
            jd_score = round(min(1.0, max(0.25, 0.30 + 0.70 * (len(matched_skills) / len(jd_skills[:5])))), 2)
        else:
            jd_score = 0.80 if matched_skills else 0.65

        en_notes: list[str] = []
        ar_notes: list[str] = []
        if cited_facts:
            en_notes.append(f"Strong CV grounding — you backed your story with real evidence ({cited_facts[0]}).")
            ar_notes.append("ربطت إجابتك بإنجاز حقيقي من السي ڤي بتاعك وده بيخلّي كلامك مقنع جداً.")
        elif missed_facts:
            en_notes.append(f"Consider citing a concrete metric from your CV, such as: '{missed_facts[0]}'.")
            ar_notes.append(f"جرّب تضيف رقم أو نتيجة من السي ڤي زي: '{missed_facts[0]}'.")
        else:
            en_notes.append("Clear explanation — adding one quantified metric makes your STAR impact stronger.")
            ar_notes.append("شرحك واضح — لو زوّدت رقم يوضّح النتيجة إجابتك هتبقى أقوى في الإنترفيو.")

        if ungrounded_numbers:
            en_notes.append(
                f"Watch out: {', '.join(ungrounded_numbers)} wasn't found in your uploaded CV chunks — double-check metric consistency."
            )
            ar_notes.append(
                f"خد بالك: الرقم ({', '.join(ungrounded_numbers)}) مش موجود في السي ڤي المرفوع — اتأكد إن الأرقام متطابقة."
            )

        if missing_skills:
            en_notes.append(f"To align tighter with the role, weave in: {', '.join(missing_skills[:3])}.")
            ar_notes.append(f"عشان تقرّب أكتر لمتطلبات الوظيفة، اربط كلامك بـ: {', '.join(missing_skills[:3])}.")

        return GroundedAnswerVerification(
            faithfulness_score=faithfulness,
            jd_alignment_score=jd_score,
            quantified_impact_used=quantified_used,
            cited_facts=cited_facts[:3],
            missed_high_impact_facts=missed_facts[:3],
            matched_jd_skills=matched_skills,
            missing_jd_skills=missing_skills,
            ungrounded_numeric_claims=ungrounded_numbers,
            teddy_feedback_en=" ".join(en_notes),
            teddy_feedback_masri=" ".join(ar_notes),
            supporting_chunks=cv_hits[:3],
        )
