"""OpenTelemetry setup and SQLite telemetry ledger for latency/cost analytics."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Literal

import aiosqlite
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import BaseModel, Field

TierKind = Literal["fast", "reasoning", "deterministic"]

_TRACER_CONFIGURED = False
_MEMORY_EXPORTER: InMemorySpanExporter | None = None


class NodeTelemetry(BaseModel):
    """Per-node execution telemetry captured during a tutor graph turn."""

    trace_id: str = ""
    node: str
    agent_pal: str
    provider: str
    model: str
    tier: TierKind
    latency_ms: float
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    retries: int = 0
    fallback_used: bool = False


class TierStats(BaseModel):
    calls: int = 0
    avg_latency_ms: float = 0.0
    total_tokens: int = 0
    total_cost_usd: float = 0.0


class TelemetrySummary(BaseModel):
    total_runs: int = 0
    p50_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0
    avg_latency_ms: float = 0.0
    avg_ttft_ms: float = 0.0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float = 0.0
    avg_cost_per_turn_usd: float = 0.0
    guardrail_trigger_count: int = 0
    fallback_count: int = 0
    by_tier: dict[str, TierStats] = Field(default_factory=dict)


def configure_telemetry(
    service_name: str = "open-voice-agentic",
    exporter: SpanExporter | None = None,
    enable_in_memory: bool = True,
) -> InMemorySpanExporter | None:
    """Configure the global OpenTelemetry tracer provider once per process."""
    global _TRACER_CONFIGURED, _MEMORY_EXPORTER
    if _TRACER_CONFIGURED:
        return _MEMORY_EXPORTER

    resource = Resource(attributes={"service.name": service_name})
    provider = TracerProvider(resource=resource)
    if enable_in_memory:
        _MEMORY_EXPORTER = InMemorySpanExporter()
        provider.add_span_processor(SimpleSpanProcessor(_MEMORY_EXPORTER))
    if exporter is not None:
        provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    _TRACER_CONFIGURED = True
    return _MEMORY_EXPORTER


def get_tracer(name: str = "open_voice") -> trace.Tracer:
    """Return an OpenTelemetry tracer (configuring defaults if needed)."""
    if not _TRACER_CONFIGURED:
        configure_telemetry()
    return trace.get_tracer(name)


def get_memory_exporter() -> InMemorySpanExporter | None:
    return _MEMORY_EXPORTER


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(ordered[lo], 2)
    weight = idx - lo
    return round(ordered[lo] * (1.0 - weight) + ordered[hi] * weight, 2)


class TelemetryLedger:
    """Async SQLite ledger storing per-turn latency, token usage, and cost metrics."""

    def __init__(self, db_path: Path | str = Path("data/open_voice.db")) -> None:
        self.db_path = str(db_path)
        self._conn: aiosqlite.Connection | None = None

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
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telemetry_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trace_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                learner_id TEXT NOT NULL,
                mode TEXT NOT NULL,
                total_latency_ms REAL NOT NULL,
                ttft_ms REAL NOT NULL,
                input_tokens INTEGER NOT NULL,
                output_tokens INTEGER NOT NULL,
                total_cost_usd REAL NOT NULL,
                guardrail_triggered INTEGER NOT NULL DEFAULT 0,
                fallback_count INTEGER NOT NULL DEFAULT 0,
                nodes_json TEXT NOT NULL,
                created_at REAL NOT NULL
            )
            """
        )
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None and getattr(self, "_owns_conn", False):
            await self._conn.close()
        self._conn = None

    def _require_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("TelemetryLedger.init() must be called before use.")
        return self._conn

    async def record_turn(
        self,
        *,
        trace_id: str,
        session_id: str,
        learner_id: str,
        mode: str,
        total_latency_ms: float,
        ttft_ms: float,
        guardrail_triggered: bool,
        nodes: list[NodeTelemetry],
    ) -> None:
        conn = self._require_conn()
        input_tokens = sum(n.input_tokens for n in nodes)
        output_tokens = sum(n.output_tokens for n in nodes)
        total_cost = round(sum(n.estimated_cost_usd for n in nodes), 8)
        fallbacks = sum(1 for n in nodes if n.fallback_used)
        nodes_payload = json.dumps([n.model_dump() for n in nodes], ensure_ascii=False)
        await conn.execute(
            """
            INSERT INTO telemetry_runs (
                trace_id, session_id, learner_id, mode,
                total_latency_ms, ttft_ms, input_tokens, output_tokens,
                total_cost_usd, guardrail_triggered, fallback_count,
                nodes_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trace_id,
                session_id,
                learner_id,
                mode,
                round(total_latency_ms, 2),
                round(ttft_ms, 2),
                input_tokens,
                output_tokens,
                total_cost,
                1 if guardrail_triggered else 0,
                fallbacks,
                nodes_payload,
                time.time(),
            ),
        )
        await conn.commit()

    async def get_summary(self) -> TelemetrySummary:
        conn = self._require_conn()
        cursor = await conn.execute(
            """
            SELECT total_latency_ms, ttft_ms, input_tokens, output_tokens,
                   total_cost_usd, guardrail_triggered, fallback_count, nodes_json
            FROM telemetry_runs
            ORDER BY id DESC
            """
        )
        rows = await cursor.fetchall()
        if not rows:
            return TelemetrySummary()

        latencies = [float(r["total_latency_ms"]) for r in rows]
        ttfts = [float(r["ttft_ms"]) for r in rows]
        total_in = sum(int(r["input_tokens"]) for r in rows)
        total_out = sum(int(r["output_tokens"]) for r in rows)
        total_cost = sum(float(r["total_cost_usd"]) for r in rows)
        guardrails = sum(int(r["guardrail_triggered"]) for r in rows)
        fallbacks = sum(int(r["fallback_count"]) for r in rows)

        tier_acc: dict[str, dict[str, float]] = {}
        for row in rows:
            for node_dict in json.loads(row["nodes_json"]):
                tier = node_dict.get("tier", "deterministic")
                bucket = tier_acc.setdefault(
                    tier, {"calls": 0.0, "latency_sum": 0.0, "tokens": 0.0, "cost": 0.0}
                )
                bucket["calls"] += 1
                bucket["latency_sum"] += float(node_dict.get("latency_ms", 0.0))
                bucket["tokens"] += int(node_dict.get("input_tokens", 0)) + int(
                    node_dict.get("output_tokens", 0)
                )
                bucket["cost"] += float(node_dict.get("estimated_cost_usd", 0.0))

        by_tier = {
            tier: TierStats(
                calls=int(vals["calls"]),
                avg_latency_ms=round(vals["latency_sum"] / vals["calls"], 2) if vals["calls"] else 0.0,
                total_tokens=int(vals["tokens"]),
                total_cost_usd=round(vals["cost"], 8),
            )
            for tier, vals in tier_acc.items()
        }

        n = len(rows)
        return TelemetrySummary(
            total_runs=n,
            p50_latency_ms=_percentile(latencies, 50),
            p95_latency_ms=_percentile(latencies, 95),
            avg_latency_ms=round(sum(latencies) / n, 2),
            avg_ttft_ms=round(sum(ttfts) / n, 2),
            total_input_tokens=total_in,
            total_output_tokens=total_out,
            total_cost_usd=round(total_cost, 8),
            avg_cost_per_turn_usd=round(total_cost / n, 8),
            guardrail_trigger_count=guardrails,
            fallback_count=fallbacks,
            by_tier=by_tier,
        )
