# Open Voice

An Agentic AI English learning platform with 44 CEFR-aligned lessons (A1–B2+), 9 specialized Pal personas, Egyptian Arabic (`مصري` / `ar-EG`) L1 scaffolding, **LangGraph** multi-agent orchestration, **full-duplex WebSocket voice streaming** (adaptive VAD, mid-stream TTS barge-in cancellation, and acoustic word-stress + L1→L2 phonology scoring), **3-tier SQLite learner memory** (FTS5 BM25 + dense vector RRF search, semantic error graph, and SM-2 spaced repetition), **tiered LLM routing**, and **OpenTelemetry** tracing.

> The static frontend in `dist/` remains 100% functional offline and progressively unlocks live multi-agent text and duplex voice streaming when served by the FastAPI backend.

## Architecture

```mermaid
flowchart TD
    UI["dist/ Frontend (Web Audio 16kHz PCM + Masri RTL)"] -->|"REST / SSE / Duplex WebSocket"| API["FastAPI Backend (/api/v1)"]
    API --> Voice["VoiceSessionController<br/>(StreamingVAD + Barge-In State Machine)"]
    Voice --> STT["SpeechToTextEngine<br/>(Whisper Word Timestamps / Gemini / Local)"]
    Voice --> Pron["Milo PronunciationScorer<br/>(WPM, SNR, Word-Stress Z-Score, ar-EG Phonology)"]
    STT --> Orch["Orchestrator Node<br/>(Curriculum + 3-Tier Memory Snapshot)"]
    API --> Orch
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
    Pron --> Memory
    Memory --> TTS["TextToSpeechEngine<br/>(Chunked 16kHz PCM Stream · Cancellable on Barge-In)"]
    TTS --> UI
```

### Core Engineering Highlights

- **Full-Duplex Voice Pipeline & Live Barge-In** (`src/open_voice/voice/`):
  - `StreamingVAD`: Adaptive EMA noise-floor + Zero-Crossing Rate (ZCR) detector over 20ms 16kHz PCM16 frames with onset hysteresis, silence hangover endpointing, and instant `barge_in` emission when the user speaks over assistant TTS playback.
  - `VoiceSessionController`: Async duplex state machine over `WS /api/v1/voice/ws/{session_id}` that cancels in-flight TTS streaming `asyncio.Task`s within milliseconds on barge-in and flushes client playback buffers via `barge_in_ack`.
  - `PronunciationScorer` (*Milo*): Evaluates 16kHz waveforms for WPM & articulation pacing, SNR/dynamic range, word-level stress prominence z-scores against target contrast words (e.g., *Saturday*, *First/Next/Finally*), and Egyptian Arabic L1→L2 phonological drills (`/θ, ð/`, aspirated `/p/`, voiced `/v/`, consonant clusters), feeding observations directly into the learner's Semantic Error Graph.
- **Single-Source Curriculum Registry**: `scripts/sync_curriculum.py` syncs the 9 pals, 3 stages, 7 worlds, 21 units, 44 lessons, and 3 enriched conversation scenarios directly from `dist/*.js` into `src/open_voice/curriculum/catalog.json`.
- **Provider-Agnostic Tiered LLM & Voice Routing** (`src/open_voice/llm/router.py`, `src/open_voice/voice/providers.py`): Supports `openai` (any OpenAI-compatible endpoint including Groq, OpenRouter, `faster-whisper-server`, or Ollama), `gemini`, `anthropic`, and zero-key deterministic `local` engines (`OPEN_VOICE_LLM_PROVIDER=auto`). Includes strict Pydantic v2 validation, JSON self-repair retry loops, token/cost estimation, and automatic fallback telemetry.
- **3-Tier Learner Memory** (`src/open_voice/memory/store.py`):
  1. *Episodic Memory*: SQLite FTS5 BM25 + 128-dim L2-normalized dense embeddings combined via Reciprocal Rank Fusion (RRF).
  2. *Semantic Learner Error Graph*: Tracks grammatical, structural, and phonological L1→L2 error counts, severity EMA, and mastery recovery across sessions.
  3. *SM-2 Spaced Repetition Queue*: Adjusts review intervals from rubric scores and drives dynamic review synthesis.
- **Observability** (`src/open_voice/observability/telemetry.py`): OpenTelemetry spans across graph nodes, LLM calls, STT, and TTS, plus an async SQLite telemetry ledger tracking P50/P95 latency, TTFT, token counts, estimated USD cost, and per-tier routing stats.

## Quickstart

### Option A — Full Agentic Backend + Duplex Voice Frontend (Zero API Keys Required)

```bash
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn open_voice.api.app:app --reload --port 8000
```

Open `http://localhost:8000` (main learning world with Milo voice recording analysis) or `http://localhost:8000/conversation.html` (multi-agent simulator with SSE & Live Duplex Voice + Barge-in).

To connect live cloud or local models (OpenAI, Groq, OpenRouter, `faster-whisper-server`, Ollama, Gemini, or Anthropic), copy `.env.example` to `.env` and set the corresponding variables.

### Option B — Static Offline Preview Only

```bash
python3 -m http.server 8000 --directory dist
```

## API Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service status, active LLM/STT/TTS providers, model tiers, catalog counts |
| `GET` | `/api/v1/curriculum` | Stages, worlds, pals, scenarios, and lesson counts |
| `POST` | `/api/v1/tutor/sessions` | Start a stateful checkpointed conversation or lesson session |
| `POST` | `/api/v1/tutor/sessions/{session_id}/turn` | Run one parallel LangGraph turn and return full structured diagnostics |
| `POST` | `/api/v1/tutor/sessions/{session_id}/turn/stream` | Stream real-time SSE node updates, diagnostics, hints, and final reply |
| `POST` | `/api/v1/tutor/lessons/{lesson_id}/evaluate` | Evaluate a lesson transfer task with Pip, Finn, Milo, and Masri scaffolding |
| `POST` | `/api/v1/tutor/review/synthesize` | Synthesize a targeted review challenge from the learner's error graph |
| `GET` | `/api/v1/voice/capabilities` | Active STT/TTS models, sample rate (16kHz), frame size, and VAD thresholds |
| `POST` | `/api/v1/voice/pronunciation/evaluate` | Evaluate spoken WAV/PCM16 audio for WPM, word-stress z-scores, and L1→L2 drills |
| `WS` | `/api/v1/voice/ws/{session_id}` | Full-duplex 16kHz PCM voice stream with VAD endpointing & barge-in cancellation |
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

- [x] LangGraph parallel multi-agent core, Egyptian Arabic L1→L2 grammar heuristics, tiered LLM router with self-repair, 3-tier SQLite memory (FTS5 + vector RRF + SM-2), OpenTelemetry ledger, and FastAPI SSE backend.
- [x] Realtime full-duplex voice pipeline (adaptive VAD, streaming STT/TTS, server- & client-side barge-in cancellation, and Milo acoustic word-stress + L1→L2 phonology scoring).
- [ ] Agentic RAG for *English at Work* (CV + Job Description grounded mock interviews) and an MCP server exposing learner memory and review tools.
- [ ] Automated multi-turn synthetic student evaluation harness in CI, LLM-as-a-Judge calibration metrics, and cloud deployment.
