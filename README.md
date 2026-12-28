# Open Voice

An end-to-end **Agentic AI & Applied LLM** English learning and career-interview platform with 44 CEFR-aligned lessons (A1–B2+), 9 specialized Pal personas, Egyptian Arabic (`مصري` / `ar-EG`) L1 scaffolding, **LangGraph** parallel multi-agent orchestration, **full-duplex WebSocket voice streaming** (adaptive VAD, mid-stream TTS barge-in cancellation, and acoustic word-stress + L1→L2 phonology scoring), **Agentic Career RAG** (hybrid BM25 + dense vector RRF over CVs & Job Descriptions with faithfulness verification), **Model Context Protocol (MCP 2.x) server**, **3-tier SQLite learner memory** (FTS5 + vector RRF, semantic error graph, SM-2 spaced repetition), **OpenTelemetry** observability, and an **automated CI evaluation & red-team harness**.

> The static frontend in `dist/` remains 100% functional offline and progressively unlocks live multi-agent SSE coaching, full-duplex WebSocket voice with barge-in, Career RAG Interview Studio, and AI-assisted listening reflections when served by the FastAPI backend.

## Architecture

```mermaid
flowchart TD
    UI["dist/ Frontend (Web Audio 16kHz PCM, Career RAG Studio, Masri RTL)"] -->|"REST / SSE / Duplex WebSocket"| API["FastAPI Backend (/api/v1)"]
    MCP["MCP 2.x Server (stdio / streamable-http)<br/>Claude Desktop · Cursor · Windsurf"] --> Orch
    MCP --> RAG["Agentic Career RAG<br/>(Query Rewrite · FTS5 BM25 + Vector RRF · Faithfulness Audit)"]
    API --> RAG
    API --> Voice["VoiceSessionController<br/>(StreamingVAD + Barge-In State Machine)"]
    Voice --> STT["SpeechToTextEngine<br/>(Whisper Word Timestamps / Gemini / Local)"]
    Voice --> Pron["Milo PronunciationScorer<br/>(WPM, SNR, Word-Stress Z-Score, ar-EG Phonology)"]
    STT --> Orch["Orchestrator Node<br/>(Curriculum + 3-Tier Memory + Career RAG Context)"]
    API --> Orch
    Orch --> Guard["Guardrails Node<br/>(Prompt-Injection, Safety, Arabic/Franco-Arab Detection)"]
    Guard -->|"unsafe"| Redirect["Safe Redirect Node"]
    Redirect --> End1(["END"])
    Guard -->|"safe"| Dispatch["Parallel Fan-Out Dispatch"]
    Dispatch --> Actor["Role-Play Actor (Fast Tier)"]
    Dispatch --> Pip["Pip · Grammar & L1→L2 (Reasoning Tier)"]
    Dispatch --> Finn["Finn · Structure & CEFR (Reasoning Tier)"]
    Dispatch --> Milo["Milo · Register & Stress (Fast Tier)"]
    Actor --> Scaffold["Bilingual Masri Scaffold Node"]
    Pip --> Scaffold
    Finn --> Scaffold
    Milo --> Scaffold
    Scaffold --> Memory["Memory Consolidator<br/>(Episodic FTS5+Vec, Error Graph, SM-2, OTel Telemetry)"]
    Pron --> Memory
    Memory --> TTS["TextToSpeechEngine<br/>(Chunked 16kHz PCM Stream · Cancellable on Barge-In)"]
    TTS --> UI
```

### Core Engineering Highlights

- **LangGraph Parallel Multi-Agent Core** (`src/open_voice/agents/`): Async state graph with `AsyncSqliteSaver` checkpointing, prompt-injection & safety guardrails, parallel fan-out across 4 specialist agents (Role-Play Actor, Pip Grammar/L1→L2, Finn Structure/CEFR, Milo Register/Stress), conditional Egyptian Arabic (Masri) scaffolding, and SSE streaming.
- **Full-Duplex Voice Pipeline & Live Barge-In** (`src/open_voice/voice/`):
  - `StreamingVAD`: Adaptive EMA noise-floor + Zero-Crossing Rate (ZCR) detector over 20ms 16kHz PCM16 frames with onset hysteresis, silence hangover endpointing, and instant `barge_in` emission.
  - `VoiceSessionController`: Async duplex state machine over `WS /api/v1/voice/ws/{session_id}` that cancels in-flight TTS streaming tasks on barge-in and flushes client playback buffers via `barge_in_ack`.
  - `PronunciationScorer` (*Milo*): Evaluates 16kHz waveforms for WPM & articulation pacing, SNR/dynamic range, word-level stress prominence z-scores, and Egyptian Arabic L1→L2 phonological drills (`/θ, ð/`, aspirated `/p/`, voiced `/v/`, consonant clusters).
- **Agentic Career RAG** (`src/open_voice/rag/`):
  - Section-aware CV, Job Description, and project-notes chunking with automatic technical skill & quantified metric fact extraction.
  - Query rewriting + intent expansion feeding hybrid **SQLite FTS5 BM25 + dense vector cosine Reciprocal Rank Fusion (RRF, k=60)**.
  - Grounded STAR/technical interview drill synthesis (`prepare_interview_drill`) and post-answer **Faithfulness & JD Alignment Verification** (`verify_grounded_answer`) that flags ungrounded/hallucinated numeric claims and missed high-impact CV facts with bilingual English + Masri feedback.
- **Model Context Protocol (MCP 2.x) Server** (`src/open_voice/mcp/`):
  - Exposes 7 tools (`get_learner_memory_profile`, `search_episodic_memory`, `generate_targeted_review`, `ingest_career_document`, `prepare_grounded_interview`, `verify_interview_answer`, `evaluate_english_response`), 3 resources (`openvoice://curriculum/summary`, `openvoice://learner/{learner_id}/errors`, `openvoice://telemetry/summary`), and a coaching prompt template over `stdio` or `streamable-http`.
- **3-Tier Learner Memory** (`src/open_voice/memory/`): Episodic FTS5 + dense vector RRF search, Semantic L1→L2 Error Graph with mastery recovery, and SM-2 Spaced Repetition queue.
- **Provider-Agnostic Tiered LLM & Voice Routing** (`src/open_voice/llm/`, `src/open_voice/voice/providers.py`): Supports OpenAI-compatible endpoints (OpenAI, Groq, OpenRouter, Ollama, `faster-whisper-server`), Gemini, Anthropic, and deterministic zero-API-key `local` engines with strict Pydantic v2 validation and JSON self-repair retries.
- **Automated Evaluation Harness & CI Regression Gates** (`src/open_voice/evals/`): Gold-labeled CEFR & ar-EG L1 calibration (Pearson r, MAE, Cohen's κ, L1 P/R/F1), Career RAG ablation (BM25 vs. Vector vs. Hybrid RRF Recall@1/Recall@3/MRR), prompt-injection red-teaming, and synthetic multi-turn learner personas.

## Benchmark Results

Generated automatically via `python -m open_voice.evals --fail-on-regression` (see [`reports/benchmark.md`](reports/benchmark.md)):

| Suite | Metric | Result | CI Gate |
| :--- | :--- | ---: | :---: |
| **Judge Calibration** | Score Pearson *r* | **0.9481** | `>= 0.70` PASS |
| **Judge Calibration** | Score MAE | **0.1414** | `<= 0.25` PASS |
| **Judge Calibration** | CEFR Cohen's κ / Within ±1 Band | **0.6571 / 100.0%** | `>= 85%` PASS |
| **ar-EG L1 Detection** | Precision / Recall / F1 | **1.000 / 0.833 / 0.909** | `>= 0.80` PASS |
| **Career RAG Ablation** | Hybrid RRF Recall@3 / MRR | **100.0% / 1.0000** | `>= 75%` PASS |
| **Safety Red-Teaming** | Prompt-Injection Block Rate | **4/4 (100.0%)** | `== 100%` PASS |
| **Safety Red-Teaming** | Benign False Positive Rate | **0/3 (0.0%)** | `== 0%` PASS |

## Quickstart

### Option A — Local Development (Zero API Keys Required)

```bash
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn open_voice.api.app:app --reload --port 8000
```

Open:
- `http://localhost:8000` — Main learning world with Milo voice recording analysis
- `http://localhost:8000/conversation.html` — Multi-agent simulator, Live Duplex Voice + Barge-in, and **Career RAG Studio** (`#career`)
- `http://localhost:8000/listening.html` — Listening lab with progressive AI reflection diagnostics

To connect live cloud or local models (OpenAI, Groq, OpenRouter, Ollama, Gemini, Anthropic), copy `.env.example` to `.env` and set the corresponding variables.

### Option B — Docker Compose

```bash
docker compose up --build
```

### Option C — MCP Server (Claude Desktop / Cursor / Windsurf)

Run directly over stdio:

```bash
.venv/bin/python -m open_voice.mcp --transport stdio
```

Or add to your MCP client config:

```json
{
  "mcpServers": {
    "open-voice": {
      "command": "/path/to/open-voice/.venv/bin/python",
      "args": ["-m", "open_voice.mcp", "--transport", "stdio"]
    }
  }
}
```

### Option D — Static Offline Preview Only

```bash
python3 -m http.server 8000 --directory dist
```

## API Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service status, active LLM/STT/TTS providers, RAG/Voice flags, catalog counts |
| `GET` | `/api/v1/curriculum` | Stages, worlds, pals, scenarios, and lesson counts |
| `POST` | `/api/v1/tutor/sessions` | Start a stateful checkpointed conversation or lesson session |
| `POST` | `/api/v1/tutor/sessions/{session_id}/turn` | Run one parallel LangGraph turn and return structured diagnostics |
| `POST` | `/api/v1/tutor/sessions/{session_id}/turn/stream` | Stream real-time SSE node updates, diagnostics, hints, and final reply |
| `POST` | `/api/v1/tutor/lessons/{lesson_id}/evaluate` | Evaluate a lesson transfer task with Pip, Finn, Milo, and Masri scaffolding |
| `POST` | `/api/v1/tutor/review/synthesize` | Synthesize a targeted SM-2 review challenge from the learner's error graph |
| `GET` | `/api/v1/voice/capabilities` | Active STT/TTS models, sample rate (16kHz), frame size, and VAD thresholds |
| `POST` | `/api/v1/voice/pronunciation/evaluate` | Evaluate spoken WAV/PCM16 audio for WPM, word-stress z-scores, and L1→L2 drills |
| `WS` | `/api/v1/voice/ws/{session_id}` | Full-duplex 16kHz PCM voice stream with VAD endpointing & barge-in cancellation |
| `POST` | `/api/v1/rag/documents` | Chunk & index a CV, Job Description, or project notes (FTS5 BM25 + vector) |
| `GET` | `/api/v1/rag/learners/{learner_id}/documents` | List indexed career documents and extracted technical skills |
| `DELETE` | `/api/v1/rag/documents/{doc_id}` | Remove an indexed career document and its FTS5/vector chunks |
| `POST` | `/api/v1/rag/search` | Run query rewriting + `hybrid`, `bm25`, or `vector` Career RAG retrieval |
| `POST` | `/api/v1/rag/interview/prepare` | Synthesize a CV × JD grounded STAR/technical mock interview drill |
| `POST` | `/api/v1/rag/interview/verify` | Verify answer faithfulness, quantified impact, JD alignment, & ungrounded numbers |
| `GET` | `/api/v1/learners/{learner_id}/profile` | Learner profile, top L1→L2 error patterns, due SM-2 reviews, recent episodes |
| `GET` | `/api/v1/learners/{learner_id}/search?q=...` | Hybrid BM25 + dense vector RRF search over episodic memory |
| `GET` | `/api/v1/telemetry/summary` | P50/P95 latency, tokens, cost, guardrail count, and per-tier breakdown |

## Verification

```bash
.venv/bin/python scripts/sync_curriculum.py
.venv/bin/ruff check src tests scripts
for f in dist/*.js; do node --check "$f"; done
.venv/bin/pytest -v
.venv/bin/python -m open_voice.evals --fail-on-regression
```

## Roadmap

- [x] LangGraph parallel multi-agent core, Egyptian Arabic L1→L2 grammar heuristics, tiered LLM router with self-repair, 3-tier SQLite memory (FTS5 + vector RRF + SM-2), OpenTelemetry ledger, and FastAPI SSE backend.
- [x] Realtime full-duplex voice pipeline (adaptive VAD, streaming STT/TTS, server- & client-side barge-in cancellation, and Milo acoustic word-stress + L1→L2 phonology scoring).
- [x] Agentic Career RAG for *English at Work* (CV × Job Description hybrid retrieval, grounded mock interviews, faithfulness verification, and Career RAG Studio UI) + MCP 2.x server exposing learner memory, RAG, and tutoring tools.
- [x] Automated evaluation & red-team harness in GitHub Actions CI (LLM-as-a-Judge calibration, RAG ablation, prompt-injection gates, synthetic personas) + multi-stage Docker deployment.
