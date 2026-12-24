# Open Voice

An Agentic AI English learning platform with 44 CEFR-aligned lessons (A1–B2+), 9 specialized Pal personas, Egyptian Arabic (`مصري` / `ar-EG`) L1 scaffolding, **LangGraph** multi-agent orchestration, **3-tier SQLite learner memory** (episodic FTS5 + dense vector RRF search, semantic L1→L2 error graph, and SM-2 spaced repetition), **tiered LLM routing**, and **OpenTelemetry** tracing.

> The original static frontend in `dist/` remains 100% functional offline and progressively unlocks live multi-agent features when served by the FastAPI backend.

## Architecture (Phase 1)

```mermaid
flowchart TD
    UI["dist/ Frontend (English LTR + Masri RTL)"] -->|"REST / SSE Stream"| API["FastAPI Backend (/api/v1)"]
    API --> Orch["Orchestrator Node<br/>(Curriculum + 3-Tier Memory Snapshot)"]
    Orch --> Guard["Guardrails Node<br/>(Injection, Safety, Arabic/Franco-Arab Detection)"]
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
    Scaffold --> Memory["Memory Consolidator<br/>(Episodic FTS5+Vec, Error Graph, SM-2, Telemetry)"]
    Memory --> End2(["END"])
```

### Key AI Engineering Highlights

- **Single-Source Curriculum Registry**: `scripts/sync_curriculum.py` extracts the 9 pals, 3 stages, 7 worlds, 21 units, 44 lessons, and 3 enriched conversation scenarios (goals + hidden constraints) directly from `dist/*.js` into `src/open_voice/curriculum/catalog.json`.
- **Provider-Agnostic Tiered LLM Router** (`src/open_voice/llm/router.py`): Supports `openai` (any OpenAI-compatible base URL including OpenRouter, Groq, or Ollama), `gemini`, `anthropic`, and a zero-key deterministic `local` heuristic linguistic engine (`OPEN_VOICE_LLM_PROVIDER=auto`). Includes strict Pydantic v2 validation, JSON self-repair retry loops, token/cost estimation, and automatic fallback telemetry.
- **Egyptian Arabic L1→L2 Error Detection**: Tracks transfer patterns common to Egyptian Arabic speakers (missing copula `am/is/are`, preposition transfer like *married from* / *afraid from* / *depends from*, definite article overuse before general nouns, tense mismatch, subject-verb agreement, and Arabic/Franco-Arab code-switching).
- **3-Tier Learner Memory** (`src/open_voice/memory/store.py`):
  1. *Episodic Memory*: SQLite FTS5 BM25 + 128-dim L2-normalized dense embeddings combined via Reciprocal Rank Fusion (RRF).
  2. *Semantic Learner Error Graph*: Tracks error frequency, severity EMA, and mastery recovery across sessions.
  3. *SM-2 Spaced Repetition Queue*: Adjusts review intervals from learner rubric scores and feeds the AI Review Synthesizer.
- **Observability** (`src/open_voice/observability/telemetry.py`): OpenTelemetry spans per graph node and LLM call, plus an async SQLite telemetry ledger tracking P50/P95 latency, TTFT, token counts, estimated USD cost, guardrail triggers, and per-tier routing stats.

## Quickstart

### Option A — Full Agentic Backend + Frontend (Zero API Keys Required)

```bash
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn open_voice.api.app:app --reload --port 8000
```

Open `http://localhost:8000` (main learning world) or `http://localhost:8000/conversation.html` (live streaming multi-agent simulator).

To connect a live LLM provider (OpenAI, OpenRouter, Groq, Ollama, Gemini, or Anthropic), copy `.env.example` to `.env` and set the corresponding key(s). `OPEN_VOICE_LLM_PROVIDER=auto` automatically detects configured keys and falls back to `local` when unavailable.

### Option B — Static Offline Preview Only

```bash
python3 -m http.server 8000 --directory dist
```

## API Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service status, active provider, fast/reasoning models, catalog counts |
| `GET` | `/api/v1/curriculum` | Stages, worlds, pals, scenarios, and lesson counts |
| `POST` | `/api/v1/tutor/sessions` | Start a stateful checkpointed conversation or lesson session |
| `POST` | `/api/v1/tutor/sessions/{session_id}/turn` | Run one parallel LangGraph turn and return full structured diagnostics |
| `POST` | `/api/v1/tutor/sessions/{session_id}/turn/stream` | Stream real-time SSE node updates, diagnostics, hints, and final reply |
| `POST` | `/api/v1/tutor/lessons/{lesson_id}/evaluate` | Evaluate a lesson transfer task with Pip, Finn, Milo, and Masri scaffolding |
| `POST` | `/api/v1/tutor/review/synthesize` | Synthesize a targeted review challenge from the learner's error graph |
| `GET` | `/api/v1/learners/{learner_id}/profile` | Learner profile, top L1→L2 error patterns, due SM-2 reviews, recent episodes |
| `GET` | `/api/v1/learners/{learner_id}/search?q=...` | Hybrid BM25 + dense vector RRF search over episodic memory |
| `GET` | `/api/v1/telemetry/summary` | P50/P95 latency, tokens, cost, guardrail count, and per-tier breakdown |

## Verification

```bash
.venv/bin/python scripts/sync_curriculum.py
.venv/bin/pytest -v
.venv/bin/ruff check src tests scripts
```

## Roadmap

- **Phase 1 (Completed)** — LangGraph parallel multi-agent core, Egyptian Arabic L1→L2 heuristics, tiered LLM router with self-repair, 3-tier SQLite memory (FTS5 + vector RRF + SM-2), OpenTelemetry telemetry ledger, FastAPI SSE backend, and progressive `dist/` integration.
- **Phase 2 (Planned)** — Realtime streaming voice pipeline (VAD, STT, TTS, barge-in, word-level pronunciation scoring wired to Pal expressions).
- **Phase 3 (Planned)** — Agentic RAG for *English at Work* (CV + Job Description grounded mock interviews) and an MCP server exposing learner memory and review tools.
- **Phase 4 (Planned)** — Automated multi-turn synthetic student evaluation harness in CI, LLM-as-a-Judge calibration metrics, and cloud deployment.

## Development checkpoints

Each completed stage gets a descriptive commit on `main`.
