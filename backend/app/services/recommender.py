from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from app.config import Settings
from app.db import NeonDatabase

logger = logging.getLogger(__name__)


class RecommenderService:
    """
    Loads precomputed MovieLens artifacts into memory at FastAPI startup and serves:
    - Genre lists & popularity cold-start feeds
    - v1 Content-based item similarity (precomputed top-K cosine neighbors)
    - v2 Hybrid / TruncatedSVD similarity & optional Neon pgvector retrieval
    - v2 Personalized user recommendations with graceful popularity fallback
    """

    def __init__(self, settings: Settings, db: NeonDatabase) -> None:
        self.settings = settings
        self.db = db

        self.artifacts_loaded: bool = False
        self.artifact_version: str | None = None
        self.records: dict[int, dict[str, Any]] = {}
        self.ordered_movie_ids: list[int] = []
        self.movie_to_row: dict[int, int] = {}
        self.popularity_ranked_ids: list[int] = []
        self.genres: list[str] = []
        self.genre_popularity: dict[str, list[int]] = {}
        self.content_neighbors: dict[int, list[tuple[int, float]]] = {}
        self.svd_embeddings: np.ndarray | None = None

    def load_artifacts(self) -> None:
        artifacts_dir: Path = self.settings.artifacts_dir
        catalog_path = artifacts_dir / "catalog.joblib"
        neighbors_path = artifacts_dir / "content_neighbors.joblib"
        embeddings_path = artifacts_dir / "svd_embeddings.npy"
        manifest_path = artifacts_dir / "manifest.json"

        if not catalog_path.exists() or not neighbors_path.exists():
            logger.warning(
                "Precomputed artifacts not found in %s. Run scripts/build_artifacts.py first.",
                artifacts_dir,
            )
            self.artifacts_loaded = False
            return

        catalog = joblib.load(catalog_path)
        self.records = catalog["records"]
        self.ordered_movie_ids = catalog["ordered_movie_ids"]
        self.movie_to_row = catalog["movie_to_row"]
        self.popularity_ranked_ids = catalog["popularity_ranked_ids"]
        self.genres = catalog["genres"]
        self.genre_popularity = catalog["genre_popularity"]
        self.content_neighbors = joblib.load(neighbors_path)

        if embeddings_path.exists():
            self.svd_embeddings = np.load(embeddings_path).astype(np.float32)
        else:
            self.svd_embeddings = None

        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.artifact_version = manifest.get("artifact_version")

        self.artifacts_loaded = True
        logger.info(
            "Loaded recommendation artifacts (%s): %d movies, %d genres, svd=%s.",
            self.artifact_version or "unversioned",
            len(self.records),
            len(self.genres),
            self.svd_embeddings.shape if self.svd_embeddings is not None else None,
        )

    def get_genres(self) -> list[str]:
        return list(self.genres)

    def get_movie(self, movie_id: int) -> dict[str, Any] | None:
        rec = self.records.get(movie_id)
        return dict(rec) if rec is not None else None

    def get_popular(
        self,
        *,
        genre: str | None = None,
        page: int = 1,
        limit: int = 24,
    ) -> tuple[list[dict[str, Any]], int]:
        if genre:
            clean_genre = genre.strip()
            # Case-insensitive match against canonical genre labels
            matched_key = next(
                (g for g in self.genres if g.lower() == clean_genre.lower()),
                None,
            )
            pool = self.genre_popularity.get(matched_key, []) if matched_key else []
        else:
            pool = self.popularity_ranked_ids

        total = len(pool)
        start = max(0, (page - 1) * limit)
        end = start + limit
        items = [dict(self.records[mid]) for mid in pool[start:end] if mid in self.records]
        return items, total

    @staticmethod
    def _build_reason(base: dict[str, Any], candidate: dict[str, Any], mode: str) -> str:
        shared = [g for g in candidate.get("genres", []) if g in set(base.get("genres", []))]
        if shared:
            prefix = "Shared genres" if mode == "content" else "Hybrid taste & genres"
            return f"{prefix}: {', '.join(shared[:3])}"
        return "Collaborative vector affinity" if mode in {"hybrid", "vector"} else "Thematic similarity"

    async def _query_pgvector_neighbors(self, movie_id: int, limit: int) -> list[tuple[int, float]]:
        if not self.db.pgvector_ready:
            return []

        rows = await self.db.run_query(
            """
            SELECT m2.movie_id,
                   GREATEST(0.0, LEAST(1.0, 1.0 - (m2.embedding <=> m1.embedding))) AS similarity
            FROM movie_embeddings m1
            JOIN movie_embeddings m2 ON m2.movie_id <> m1.movie_id
            WHERE m1.movie_id = %s
            ORDER BY m2.embedding <=> m1.embedding
            LIMIT %s;
            """,
            (movie_id, limit),
            fetch="all",
        )
        return [
            (int(row["movie_id"]), round(float(row["similarity"]), 4))
            for row in (rows or [])
            if int(row["movie_id"]) in self.records
        ]

    def _svd_similarity_scores(self, movie_id: int) -> dict[int, float]:
        if self.svd_embeddings is None or movie_id not in self.movie_to_row:
            return {}
        row_idx = self.movie_to_row[movie_id]
        seed_vec = self.svd_embeddings[row_idx]
        # Embeddings are L2-normalized offline, so dot product equals cosine similarity.
        raw_cos = self.svd_embeddings @ seed_vec
        # Map [-1, 1] -> [0, 1] cleanly
        scaled = np.clip((raw_cos + 1.0) * 0.5, 0.0, 1.0)
        return {
            self.ordered_movie_ids[i]: float(scaled[i])
            for i in range(len(self.ordered_movie_ids))
            if self.ordered_movie_ids[i] != movie_id
        }

    async def recommend_for_movie(
        self,
        movie_id: int,
        *,
        mode: str = "content",
        limit: int = 18,
    ) -> tuple[dict[str, Any] | None, str, bool, list[dict[str, Any]]]:
        base = self.get_movie(movie_id)
        if base is None:
            return None, mode, False, []

        requested_mode = mode if mode in {"content", "hybrid", "vector"} else "content"
        mode_used = requested_mode
        fallback_applied = False
        ranked_pairs: list[tuple[int, float]] = []

        if requested_mode == "vector":
            if self.db.pgvector_ready:
                try:
                    ranked_pairs = await self._query_pgvector_neighbors(movie_id, limit)
                except Exception as exc:
                    logger.warning("pgvector lookup failed (%s); falling back to content.", type(exc).__name__)
                    ranked_pairs = []

            if not ranked_pairs:
                # Fall back gracefully to SVD or content artifacts
                svd_scores = self._svd_similarity_scores(movie_id)
                if svd_scores:
                    ranked_pairs = sorted(svd_scores.items(), key=lambda x: x[1], reverse=True)[:limit]
                    fallback_applied = True
                    mode_used = "hybrid"
                else:
                    ranked_pairs = self.content_neighbors.get(movie_id, [])[:limit]
                    fallback_applied = True
                    mode_used = "content"

        elif requested_mode == "hybrid":
            content_map = dict(self.content_neighbors.get(movie_id, []))
            svd_map = self._svd_similarity_scores(movie_id)

            if svd_map:
                candidate_ids = set(content_map.keys()) | set(svd_map.keys())
                candidate_ids.discard(movie_id)
                blended = [
                    (
                        cid,
                        round(0.55 * content_map.get(cid, 0.0) + 0.45 * svd_map.get(cid, 0.0), 4),
                    )
                    for cid in candidate_ids
                ]
                ranked_pairs = sorted(blended, key=lambda x: x[1], reverse=True)[:limit]
            else:
                ranked_pairs = self.content_neighbors.get(movie_id, [])[:limit]
                fallback_applied = True
                mode_used = "content"

        else:
            ranked_pairs = self.content_neighbors.get(movie_id, [])[:limit]

        # Cold-start / sparse-neighbor padding so valid seeds always return helpful results
        if len(ranked_pairs) < limit:
            existing = {mid for mid, _ in ranked_pairs} | {movie_id}
            base_genres = base.get("genres", [])
            fallback_pool = (
                self.genre_popularity.get(base_genres[0], []) if base_genres else []
            ) + self.popularity_ranked_ids

            for cand_id in fallback_pool:
                if cand_id not in existing and cand_id in self.records:
                    ranked_pairs.append((cand_id, 0.25))
                    existing.add(cand_id)
                    if not ranked_pairs:
                        fallback_applied = True
                        mode_used = "popularity"
                if len(ranked_pairs) >= limit:
                    break

        results: list[dict[str, Any]] = []
        for cand_id, sim_score in ranked_pairs[:limit]:
            if cand_id == movie_id or cand_id not in self.records:
                continue
            item = dict(self.records[cand_id])
            item["similarity_score"] = round(float(max(0.0, min(1.0, sim_score))), 4)
            item["match_reason"] = self._build_reason(base, item, mode_used)
            results.append(item)

        return base, mode_used, fallback_applied, results

    async def recommend_for_user(
        self,
        rated_items: list[tuple[int, int]],
        *,
        limit: int = 18,
    ) -> tuple[str, bool, list[dict[str, Any]]]:
        """
        v2 personalized recommendations from a user's explicit rating history.
        Falls back to popularity cold-start when history is empty.
        """
        rated_ids = {mid for mid, _ in rated_items}
        if not rated_items or self.svd_embeddings is None:
            popular_pool = [
                mid for mid in self.popularity_ranked_ids if mid not in rated_ids
            ][:limit]
            items = []
            for idx, mid in enumerate(popular_pool):
                rec = dict(self.records[mid])
                rec["similarity_score"] = round(max(0.35, 0.9 - idx * 0.02), 4)
                rec["match_reason"] = "Popular cold-start discovery"
                items.append(rec)
            return "popularity", True, items

        # Build user taste vector from centered ratings (rating - 2.5)
        user_vec = np.zeros(self.svd_embeddings.shape[1], dtype=np.float32)
        weight_sum = 0.0
        for mid, rating in rated_items:
            row_idx = self.movie_to_row.get(mid)
            if row_idx is not None:
                weight = float(rating) - 2.5
                user_vec += weight * self.svd_embeddings[row_idx]
                weight_sum += abs(weight)

        norm = float(np.linalg.norm(user_vec))
        if weight_sum == 0.0 or norm == 0.0:
            popular_pool = [
                mid for mid in self.popularity_ranked_ids if mid not in rated_ids
            ][:limit]
            items = []
            for idx, mid in enumerate(popular_pool):
                rec = dict(self.records[mid])
                rec["similarity_score"] = round(max(0.35, 0.9 - idx * 0.02), 4)
                rec["match_reason"] = "Popular discovery fallback"
                items.append(rec)
            return "popularity", True, items

        user_unit = user_vec / norm
        raw_scores = self.svd_embeddings @ user_unit
        scaled = np.clip((raw_scores + 1.0) * 0.5, 0.0, 1.0)

        candidates = [
            (self.ordered_movie_ids[i], float(scaled[i]))
            for i in range(len(self.ordered_movie_ids))
            if self.ordered_movie_ids[i] not in rated_ids
        ]
        candidates.sort(key=lambda pair: pair[1], reverse=True)

        results: list[dict[str, Any]] = []
        for mid, score in candidates[:limit]:
            rec = dict(self.records[mid])
            rec["similarity_score"] = round(score, 4)
            rec["match_reason"] = "Matched to your rating history"
            results.append(rec)
        return "hybrid", False, results
