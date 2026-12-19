from __future__ import annotations

import logging
import re

from app.db import NeonDatabase
from app.services.recommender import RecommenderService

logger = logging.getLogger(__name__)

NON_ALNUM_PATTERN = re.compile(r"[^a-z0-9\s]+")


def _normalize_query(text: str) -> str:
    cleaned = NON_ALNUM_PATTERN.sub(" ", text.lower().strip())
    return " ".join(cleaned.split())


def _trigrams(text: str) -> set[str]:
    padded = f"  {text}  "
    if len(padded) < 3:
        return {padded}
    return {padded[i : i + 3] for i in range(len(padded) - 2)}


def compute_local_match_score(raw_query: str, title: str, normalized_title: str) -> float:
    q_norm = _normalize_query(raw_query)
    if not q_norm:
        return 0.0
    t_norm = normalized_title or _normalize_query(title)
    if t_norm == q_norm:
        return 1.0
    if t_norm.startswith(q_norm):
        return 0.94
    if q_norm in t_norm:
        return 0.85

    q_grams = _trigrams(q_norm)
    t_grams = _trigrams(t_norm)
    shared = len(q_grams & t_grams)
    union = len(q_grams | t_grams)
    return round(shared / union, 4) if union > 0 else 0.0


class SearchService:
    """
    Fuzzy title search backed by Neon pg_trgm (GIN/GiST) when enabled,
    falling back seamlessly to in-memory trigram + substring matching.
    """

    def __init__(self, db: NeonDatabase, recommender: RecommenderService) -> None:
        self.db = db
        self.recommender = recommender

    async def search(self, query: str, *, limit: int = 8) -> tuple[str, list[dict]]:
        clean_query = query.strip()
        if not clean_query:
            return "local", []

        if self.db.pg_trgm_ready:
            try:
                rows = await self.db.run_query(
                    """
                    SELECT movie_id,
                           GREATEST(
                               similarity(title, %s),
                               CASE WHEN title ILIKE %s THEN 0.85 ELSE 0.0 END
                           ) AS match_score
                    FROM movies
                    WHERE title %% %s OR title ILIKE %s
                    ORDER BY match_score DESC, popularity_score DESC
                    LIMIT %s;
                    """,
                    (clean_query, f"%{clean_query}%", clean_query, f"%{clean_query}%", limit),
                    fetch="all",
                )
                results = []
                for row in rows or []:
                    mid = int(row["movie_id"])
                    rec = self.recommender.get_movie(mid)
                    if rec is not None:
                        rec["match_score"] = round(float(max(0.0, min(1.0, row["match_score"]))), 4)
                        results.append(rec)
                if results:
                    return "pg_trgm", results
            except Exception as exc:
                logger.warning("pg_trgm query failed (%s); falling back to local search.", type(exc).__name__)

        # Local in-memory fuzzy matcher fallback
        scored: list[tuple[float, float, dict]] = []
        for rec in self.recommender.records.values():
            score = compute_local_match_score(
                clean_query,
                rec["title"],
                rec.get("normalized_title", ""),
            )
            if score >= 0.2:
                scored.append((score, float(rec.get("popularity_score", 0.0)), rec))

        scored.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
        local_results = []
        for score, _, rec in scored[:limit]:
            item = dict(rec)
            item["match_score"] = round(score, 4)
            local_results.append(item)

        return "local", local_results
