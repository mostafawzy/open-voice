"""3-tier learner memory store: episodic (FTS5 + vector RRF), semantic error graph, SM-2 review queue."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import aiosqlite

from open_voice.llm.schemas import DetectedError

from .embeddings import EmbeddingProvider, LocalHashedEmbedder, cosine_similarity
from .schemas import (
    EpisodicTurnRecord,
    ErrorPatternRecord,
    HybridSearchResult,
    LearnerProfile,
    MemoryContextSnapshot,
    ReviewItemRecord,
)

ONE_DAY_SECONDS = 86_400.0
SEVERITY_WEIGHT = {"low": 0.35, "medium": 0.65, "high": 1.0}
CEFR_ORDER = ["A1", "A2", "B1", "B2", "C1"]
FTS_TOKEN_RE = re.compile(r"[a-zA-Z0-9\u0600-\u06FF]+")


def _safe_fts_query(query: str) -> str:
    tokens = FTS_TOKEN_RE.findall(query.lower())
    if not tokens:
        return ""
    return " OR ".join(f'"{tok}"' for tok in tokens[:12])


def compute_sm2(
    *,
    overall_score: float,
    easiness_factor: float,
    interval_days: int,
    repetitions: int,
) -> tuple[float, int, int, int]:
    """Compute updated SM-2 spaced repetition state from a 0..1 score."""
    quality = max(0, min(5, round(overall_score * 5)))
    if quality < 3:
        new_reps = 0
        new_interval = 1
    else:
        new_reps = repetitions + 1
        if new_reps == 1:
            new_interval = 1
        elif new_reps == 2:
            new_interval = 6
        else:
            new_interval = min(60, max(1, round(interval_days * easiness_factor)))
    new_ef = max(
        1.3,
        round(easiness_factor + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)), 3),
    )
    return new_ef, new_interval, new_reps, quality


class MemoryStore:
    """Async SQLite 3-tier memory store keeping a single open connection (supports ':memory:')."""

    def __init__(
        self,
        db_path: Path | str = Path("data/open_voice.db"),
        embedder: EmbeddingProvider | None = None,
    ) -> None:
        self.db_path = str(db_path)
        self.embedder: EmbeddingProvider = embedder or LocalHashedEmbedder()
        self._conn: aiosqlite.Connection | None = None

    @property
    def connection(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("MemoryStore.init() must be called before accessing connection.")
        return self._conn

    async def init(self) -> None:
        if self._conn is not None:
            return
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.execute("PRAGMA foreign_keys=ON;")

        await self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS learners (
                learner_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL DEFAULT 'Learner',
                preferred_locale TEXT NOT NULL DEFAULT 'en',
                estimated_cefr TEXT NOT NULL DEFAULT 'A2',
                daily_goal INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS episodic_turns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                learner_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                lesson_or_scenario_id TEXT NOT NULL,
                mode TEXT NOT NULL,
                turn_index INTEGER NOT NULL,
                user_text TEXT NOT NULL,
                agent_reply TEXT NOT NULL,
                pal_id TEXT NOT NULL,
                grammar_score REAL NOT NULL,
                argument_score REAL NOT NULL,
                fluency_score REAL NOT NULL,
                overall_score REAL NOT NULL,
                detected_errors_json TEXT NOT NULL,
                embedding_json TEXT NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS episodic_turns_fts USING fts5(
                episode_id UNINDEXED,
                learner_id UNINDEXED,
                user_text,
                agent_reply,
                lesson_or_scenario_id
            );

            CREATE TABLE IF NOT EXISTS error_patterns (
                learner_id TEXT NOT NULL,
                category TEXT NOT NULL,
                count INTEGER NOT NULL DEFAULT 0,
                severity_ema REAL NOT NULL DEFAULT 0.5,
                mastery_score REAL NOT NULL DEFAULT 0.4,
                is_l1_arabic_transfer INTEGER NOT NULL DEFAULT 0,
                latest_example TEXT NOT NULL DEFAULT '',
                latest_correction TEXT NOT NULL DEFAULT '',
                last_seen_at REAL NOT NULL,
                PRIMARY KEY (learner_id, category)
            );

            CREATE TABLE IF NOT EXISTS review_schedule (
                learner_id TEXT NOT NULL,
                item_id TEXT NOT NULL,
                easiness_factor REAL NOT NULL DEFAULT 2.5,
                interval_days INTEGER NOT NULL DEFAULT 1,
                repetitions INTEGER NOT NULL DEFAULT 0,
                last_quality INTEGER NOT NULL DEFAULT 0,
                last_reviewed_at REAL NOT NULL,
                due_at REAL NOT NULL,
                latest_note TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (learner_id, item_id)
            );
            """
        )
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def get_or_create_learner(
        self, learner_id: str, preferred_locale: str = "en", display_name: str = "Learner"
    ) -> LearnerProfile:
        conn = self.connection
        cur = await conn.execute("SELECT * FROM learners WHERE learner_id = ?", (learner_id,))
        row = await cur.fetchone()
        if row is not None:
            return LearnerProfile(
                learner_id=row["learner_id"],
                display_name=row["display_name"],
                preferred_locale=row["preferred_locale"],
                estimated_cefr=row["estimated_cefr"],
                daily_goal=row["daily_goal"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
        now = time.time()
        await conn.execute(
            """
            INSERT INTO learners (learner_id, display_name, preferred_locale, estimated_cefr, daily_goal, created_at, updated_at)
            VALUES (?, ?, ?, 'A2', 1, ?, ?)
            """,
            (learner_id, display_name, preferred_locale, now, now),
        )
        await conn.commit()
        return LearnerProfile(
            learner_id=learner_id,
            display_name=display_name,
            preferred_locale=preferred_locale,
            estimated_cefr="A2",
            daily_goal=1,
            created_at=now,
            updated_at=now,
        )

    async def update_learner_cefr(self, learner_id: str, estimated_cefr: str, preferred_locale: str | None = None) -> None:
        if estimated_cefr not in CEFR_ORDER:
            return
        conn = self.connection
        now = time.time()
        if preferred_locale:
            await conn.execute(
                "UPDATE learners SET estimated_cefr = ?, preferred_locale = ?, updated_at = ? WHERE learner_id = ?",
                (estimated_cefr, preferred_locale, now, learner_id),
            )
        else:
            await conn.execute(
                "UPDATE learners SET estimated_cefr = ?, updated_at = ? WHERE learner_id = ?",
                (estimated_cefr, now, learner_id),
            )
        await conn.commit()

    def _row_to_episode(self, row: aiosqlite.Row) -> EpisodicTurnRecord:
        return EpisodicTurnRecord(
            id=int(row["id"]),
            learner_id=row["learner_id"],
            session_id=row["session_id"],
            lesson_or_scenario_id=row["lesson_or_scenario_id"],
            mode=row["mode"],
            turn_index=int(row["turn_index"]),
            user_text=row["user_text"],
            agent_reply=row["agent_reply"],
            pal_id=row["pal_id"],
            grammar_score=float(row["grammar_score"]),
            argument_score=float(row["argument_score"]),
            fluency_score=float(row["fluency_score"]),
            overall_score=float(row["overall_score"]),
            detected_errors=json.loads(row["detected_errors_json"]),
            created_at=float(row["created_at"]),
        )

    async def record_episode(
        self,
        *,
        learner_id: str,
        session_id: str,
        lesson_or_scenario_id: str,
        mode: str,
        turn_index: int,
        user_text: str,
        agent_reply: str,
        pal_id: str,
        grammar_score: float,
        argument_score: float,
        fluency_score: float,
        overall_score: float,
        detected_errors: list[DetectedError] | list[dict],
    ) -> EpisodicTurnRecord:
        await self.get_or_create_learner(learner_id)
        conn = self.connection
        now = time.time()
        errors_serialized = [
            e.model_dump() if isinstance(e, DetectedError) else e for e in detected_errors
        ]
        embed_text = f"{lesson_or_scenario_id} {user_text} {agent_reply}"
        embedding = self.embedder.embed(embed_text)

        cur = await conn.execute(
            """
            INSERT INTO episodic_turns (
                learner_id, session_id, lesson_or_scenario_id, mode, turn_index,
                user_text, agent_reply, pal_id,
                grammar_score, argument_score, fluency_score, overall_score,
                detected_errors_json, embedding_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                learner_id,
                session_id,
                lesson_or_scenario_id,
                mode,
                turn_index,
                user_text,
                agent_reply,
                pal_id,
                grammar_score,
                argument_score,
                fluency_score,
                overall_score,
                json.dumps(errors_serialized, ensure_ascii=False),
                json.dumps(embedding),
                now,
            ),
        )
        episode_id = int(cur.lastrowid)  # type: ignore[arg-type]
        await conn.execute(
            """
            INSERT INTO episodic_turns_fts (episode_id, learner_id, user_text, agent_reply, lesson_or_scenario_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (str(episode_id), learner_id, user_text, agent_reply, lesson_or_scenario_id),
        )
        await conn.commit()
        return EpisodicTurnRecord(
            id=episode_id,
            learner_id=learner_id,
            session_id=session_id,
            lesson_or_scenario_id=lesson_or_scenario_id,
            mode=mode,
            turn_index=turn_index,
            user_text=user_text,
            agent_reply=agent_reply,
            pal_id=pal_id,
            grammar_score=grammar_score,
            argument_score=argument_score,
            fluency_score=fluency_score,
            overall_score=overall_score,
            detected_errors=errors_serialized,
            created_at=now,
        )

    async def get_recent_episodes(self, learner_id: str, limit: int = 5) -> list[EpisodicTurnRecord]:
        conn = self.connection
        cur = await conn.execute(
            """
            SELECT * FROM episodic_turns
            WHERE learner_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (learner_id, limit),
        )
        rows = await cur.fetchall()
        return [self._row_to_episode(r) for r in rows]

    async def hybrid_search_episodes(
        self, learner_id: str, query: str, top_k: int = 3
    ) -> list[HybridSearchResult]:
        """Run BM25 (FTS5) + dense cosine vector retrieval fused via Reciprocal Rank Fusion."""
        conn = self.connection
        cur = await conn.execute(
            "SELECT * FROM episodic_turns WHERE learner_id = ? ORDER BY id DESC LIMIT 200",
            (learner_id,),
        )
        rows = await cur.fetchall()
        if not rows:
            return []

        episode_map: dict[int, tuple[EpisodicTurnRecord, list[float]]] = {}
        for r in rows:
            ep = self._row_to_episode(r)
            vec = json.loads(r["embedding_json"])
            episode_map[ep.id] = (ep, vec)

        # 1. BM25 via FTS5
        bm25_ranks: dict[int, int] = {}
        fts_query = _safe_fts_query(query)
        if fts_query:
            try:
                fts_cur = await conn.execute(
                    """
                    SELECT episode_id, bm25(episodic_turns_fts) AS rank_score
                    FROM episodic_turns_fts
                    WHERE learner_id = ? AND episodic_turns_fts MATCH ?
                    ORDER BY rank_score
                    LIMIT 25
                    """,
                    (learner_id, fts_query),
                )
                fts_rows = await fts_cur.fetchall()
                for rank_idx, f_row in enumerate(fts_rows, start=1):
                    ep_id = int(f_row["episode_id"])
                    if ep_id in episode_map:
                        bm25_ranks[ep_id] = rank_idx
            except aiosqlite.Error:
                pass

        # 2. Vector cosine similarity
        query_vec = self.embedder.embed(query)
        scored_vec: list[tuple[int, float]] = []
        for ep_id, (_, vec) in episode_map.items():
            sim = cosine_similarity(query_vec, vec)
            scored_vec.append((ep_id, sim))
        scored_vec.sort(key=lambda pair: pair[1], reverse=True)
        vec_ranks = {ep_id: idx for idx, (ep_id, _) in enumerate(scored_vec[:25], start=1)}
        vec_sims = dict(scored_vec)

        # 3. Reciprocal Rank Fusion (k = 60)
        k = 60
        results: list[HybridSearchResult] = []
        candidate_ids = set(bm25_ranks) | set(vec_ranks)
        for ep_id in candidate_ids:
            b_rank = bm25_ranks.get(ep_id)
            v_rank = vec_ranks.get(ep_id)
            rrf = (1.0 / (k + b_rank) if b_rank else 0.0) + (1.0 / (k + v_rank) if v_rank else 0.0)
            results.append(
                HybridSearchResult(
                    episode=episode_map[ep_id][0],
                    rrf_score=round(rrf, 6),
                    bm25_rank=b_rank,
                    vector_rank=v_rank,
                    cosine_similarity=round(vec_sims.get(ep_id, 0.0), 4),
                )
            )
        results.sort(key=lambda res: (res.rrf_score, res.cosine_similarity), reverse=True)
        return results[:top_k]

    async def upsert_error_patterns(
        self,
        learner_id: str,
        errors: list[DetectedError] | list[dict],
        overall_score: float,
    ) -> None:
        await self.get_or_create_learner(learner_id)
        conn = self.connection
        now = time.time()
        parsed_errors = [
            e if isinstance(e, DetectedError) else DetectedError.model_validate(e)
            for e in errors
        ]
        seen_categories: set[str] = set()

        for err in parsed_errors:
            seen_categories.add(err.category)
            sev_val = SEVERITY_WEIGHT.get(err.severity, 0.65)
            cur = await conn.execute(
                "SELECT count, severity_ema, mastery_score FROM error_patterns WHERE learner_id = ? AND category = ?",
                (learner_id, err.category),
            )
            existing = await cur.fetchone()
            if existing is None:
                mastery = round(max(0.1, 0.55 - 0.15 * sev_val), 3)
                await conn.execute(
                    """
                    INSERT INTO error_patterns (
                        learner_id, category, count, severity_ema, mastery_score,
                        is_l1_arabic_transfer, latest_example, latest_correction, last_seen_at
                    ) VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        learner_id,
                        err.category,
                        round(sev_val, 3),
                        mastery,
                        1 if err.is_l1_arabic_transfer else 0,
                        err.span,
                        err.correction,
                        now,
                    ),
                )
            else:
                new_count = int(existing["count"]) + 1
                new_sev = round(0.6 * float(existing["severity_ema"]) + 0.4 * sev_val, 3)
                new_mastery = round(max(0.05, float(existing["mastery_score"]) - 0.10), 3)
                await conn.execute(
                    """
                    UPDATE error_patterns
                    SET count = ?, severity_ema = ?, mastery_score = ?,
                        is_l1_arabic_transfer = ?, latest_example = ?, latest_correction = ?, last_seen_at = ?
                    WHERE learner_id = ? AND category = ?
                    """,
                    (
                        new_count,
                        new_sev,
                        new_mastery,
                        1 if err.is_l1_arabic_transfer else 0,
                        err.span,
                        err.correction,
                        now,
                        learner_id,
                        err.category,
                    ),
                )

        # Improve mastery for previously observed categories that did NOT recur on a strong turn.
        if overall_score >= 0.72:
            cur = await conn.execute(
                "SELECT category, mastery_score FROM error_patterns WHERE learner_id = ?",
                (learner_id,),
            )
            rows = await cur.fetchall()
            for row in rows:
                cat = row["category"]
                if cat not in seen_categories:
                    boosted = round(min(1.0, float(row["mastery_score"]) + 0.12), 3)
                    await conn.execute(
                        "UPDATE error_patterns SET mastery_score = ? WHERE learner_id = ? AND category = ?",
                        (boosted, learner_id, cat),
                    )
        await conn.commit()

    async def get_top_error_patterns(
        self, learner_id: str, limit: int = 5
    ) -> list[ErrorPatternRecord]:
        conn = self.connection
        cur = await conn.execute(
            """
            SELECT * FROM error_patterns
            WHERE learner_id = ?
            ORDER BY mastery_score ASC, count DESC, last_seen_at DESC
            LIMIT ?
            """,
            (learner_id, limit),
        )
        rows = await cur.fetchall()
        return [
            ErrorPatternRecord(
                learner_id=r["learner_id"],
                category=r["category"],
                count=int(r["count"]),
                severity_ema=float(r["severity_ema"]),
                mastery_score=float(r["mastery_score"]),
                is_l1_arabic_transfer=bool(r["is_l1_arabic_transfer"]),
                latest_example=r["latest_example"],
                latest_correction=r["latest_correction"],
                last_seen_at=float(r["last_seen_at"]),
            )
            for r in rows
        ]

    async def update_review_schedule(
        self,
        learner_id: str,
        item_id: str,
        overall_score: float,
        note: str = "",
        now: float | None = None,
    ) -> ReviewItemRecord:
        await self.get_or_create_learner(learner_id)
        conn = self.connection
        ts = time.time() if now is None else now
        cur = await conn.execute(
            "SELECT * FROM review_schedule WHERE learner_id = ? AND item_id = ?",
            (learner_id, item_id),
        )
        row = await cur.fetchone()
        ef = float(row["easiness_factor"]) if row else 2.5
        interval = int(row["interval_days"]) if row else 1
        reps = int(row["repetitions"]) if row else 0

        new_ef, new_interval, new_reps, quality = compute_sm2(
            overall_score=overall_score,
            easiness_factor=ef,
            interval_days=interval,
            repetitions=reps,
        )
        due_at = ts + new_interval * ONE_DAY_SECONDS
        latest_note = note or (row["latest_note"] if row else "")
        await conn.execute(
            """
            INSERT INTO review_schedule (
                learner_id, item_id, easiness_factor, interval_days, repetitions,
                last_quality, last_reviewed_at, due_at, latest_note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(learner_id, item_id) DO UPDATE SET
                easiness_factor = excluded.easiness_factor,
                interval_days = excluded.interval_days,
                repetitions = excluded.repetitions,
                last_quality = excluded.last_quality,
                last_reviewed_at = excluded.last_reviewed_at,
                due_at = excluded.due_at,
                latest_note = excluded.latest_note
            """,
            (learner_id, item_id, new_ef, new_interval, new_reps, quality, ts, due_at, latest_note),
        )
        await conn.commit()
        return ReviewItemRecord(
            learner_id=learner_id,
            item_id=item_id,
            easiness_factor=new_ef,
            interval_days=new_interval,
            repetitions=new_reps,
            last_quality=quality,
            last_reviewed_at=ts,
            due_at=due_at,
            latest_note=latest_note,
            is_due=False,
        )

    async def get_review_queue(self, learner_id: str, now: float | None = None) -> list[ReviewItemRecord]:
        conn = self.connection
        ts = time.time() if now is None else now
        cur = await conn.execute(
            """
            SELECT * FROM review_schedule
            WHERE learner_id = ?
            ORDER BY due_at ASC
            """,
            (learner_id,),
        )
        rows = await cur.fetchall()
        return [
            ReviewItemRecord(
                learner_id=r["learner_id"],
                item_id=r["item_id"],
                easiness_factor=float(r["easiness_factor"]),
                interval_days=int(r["interval_days"]),
                repetitions=int(r["repetitions"]),
                last_quality=int(r["last_quality"]),
                last_reviewed_at=float(r["last_reviewed_at"]),
                due_at=float(r["due_at"]),
                latest_note=r["latest_note"],
                is_due=float(r["due_at"]) <= ts,
            )
            for r in rows
        ]

    async def get_learner_snapshot(
        self, learner_id: str, query_context: str = "", preferred_locale: str = "en"
    ) -> MemoryContextSnapshot:
        profile = await self.get_or_create_learner(learner_id, preferred_locale=preferred_locale)
        top_errors = await self.get_top_error_patterns(learner_id, limit=5)
        recent = await self.get_recent_episodes(learner_id, limit=5)
        relevant = (
            await self.hybrid_search_episodes(learner_id, query_context, top_k=3)
            if query_context.strip()
            else []
        )
        queue = await self.get_review_queue(learner_id)
        due_count = sum(1 for item in queue if item.is_due)
        return MemoryContextSnapshot(
            profile=profile,
            top_error_patterns=top_errors,
            recent_episodes=recent,
            relevant_episodes=relevant,
            due_reviews=queue,
            due_review_count=due_count,
        )
