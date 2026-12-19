from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import OrderedDict
from typing import Any

import httpx

from app.config import Settings
from app.db import NeonDatabase

logger = logging.getLogger(__name__)

OMDB_API_BASE = "https://www.omdbapi.com/"
FANART_API_BASE = "https://webservice.fanart.tv/v3.2"


def format_imdb_id(raw_imdb_id: Any) -> str | None:
    """
    Normalize MovieLens links.csv imdbId values into OMDb/Fanart 'tt0133093' format.
    Zero-pads numeric IDs to at least 7 digits.
    """
    if raw_imdb_id is None:
        return None
    text = str(raw_imdb_id).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    if text.endswith(".0"):
        text = text[:-2]
    if text.lower().startswith("tt"):
        text = text[2:]
    digits = re.sub(r"\D", "", text)
    if not digits:
        return None
    return f"tt{digits.zfill(7)}"


def _clean_omdb_value(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    if not cleaned or cleaned.upper() == "N/A":
        return None
    return cleaned


def _parse_runtime(value: Any) -> int | None:
    cleaned = _clean_omdb_value(value)
    if not cleaned:
        return None
    match = re.search(r"\d+", cleaned)
    if not match:
        return None
    minutes = int(match.group(0))
    return minutes if minutes > 0 else None


def _parse_rating(value: Any) -> float | None:
    cleaned = _clean_omdb_value(value)
    if not cleaned:
        return None
    try:
        score = float(cleaned)
        return round(score, 1) if 0.0 < score <= 10.0 else None
    except ValueError:
        return None


def _parse_votes(value: Any) -> int | None:
    cleaned = _clean_omdb_value(value)
    if not cleaned:
        return None
    digits = cleaned.replace(",", "")
    try:
        count = int(digits)
        return count if count >= 0 else None
    except ValueError:
        return None


def _rewrite_fanart_thumbnail(url: str) -> str:
    """Rewrite /fanart/ URLs to /bigpreview/ for faster ~400px card thumbnails."""
    return url.replace("/fanart/", "/bigpreview/")


class MetadataService:
    """
    Async OMDb + optional Fanart.tv metadata proxy with bounded concurrency,
    in-memory LRU+TTL caching (protecting OMDb's 1,000 req/day free tier),
    optional Neon metadata_cache persistence, and graceful fallback.
    """

    def __init__(self, settings: Settings, db: NeonDatabase) -> None:
        self.settings = settings
        self.db = db
        self._client: httpx.AsyncClient | None = None
        self._semaphore = asyncio.Semaphore(max(1, settings.metadata_concurrency_limit))
        self._cache: OrderedDict[int, tuple[float, dict[str, Any]]] = OrderedDict()
        self._inflight: dict[int, asyncio.Future[dict[str, Any] | None]] = {}

    @property
    def has_omdb_key(self) -> bool:
        return self.settings.omdb_api_key is not None

    @property
    def has_fanart_key(self) -> bool:
        return self.settings.fanart_api_key is not None

    async def startup(self) -> None:
        timeout = httpx.Timeout(
            connect=self.settings.metadata_connect_timeout_seconds,
            read=self.settings.metadata_read_timeout_seconds,
            write=5.0,
            pool=5.0,
        )
        self._client = httpx.AsyncClient(timeout=timeout)
        if not self.has_omdb_key and not self.has_fanart_key:
            logger.warning(
                "OMDB_API_KEY and FANART_API_KEY are unset; metadata enrichment is disabled "
                "and local MovieLens fallback placeholders will be returned."
            )
        elif not self.has_omdb_key:
            logger.warning(
                "OMDB_API_KEY is unset; OMDb metadata enrichment is disabled."
            )

    async def shutdown(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        self._cache.clear()
        self._inflight.clear()

    def _get_memory_cache(self, movie_id: int) -> dict[str, Any] | None:
        entry = self._cache.get(movie_id)
        if entry is None:
            return None
        expires_at, payload = entry
        if expires_at < time.monotonic():
            self._cache.pop(movie_id, None)
            return None
        self._cache.move_to_end(movie_id)
        return payload

    def _set_memory_cache(self, movie_id: int, payload: dict[str, Any]) -> None:
        expires_at = time.monotonic() + self.settings.metadata_cache_ttl_seconds
        self._cache[movie_id] = (expires_at, payload)
        self._cache.move_to_end(movie_id)
        while len(self._cache) > self.settings.metadata_cache_max_size:
            self._cache.popitem(last=False)

    async def _get_db_cache(self, movie_id: int) -> dict[str, Any] | None:
        if not self.db.is_connected:
            return None
        try:
            row = await self.db.run_query(
                """
                SELECT payload
                FROM metadata_cache
                WHERE movie_id = %s AND expires_at > NOW();
                """,
                (movie_id,),
                fetch="one",
            )
            if row and isinstance(row.get("payload"), dict):
                return row["payload"]
        except Exception:
            return None
        return None

    async def _set_db_cache(self, movie_id: int, payload: dict[str, Any]) -> None:
        if not self.db.is_connected:
            return
        try:
            ttl = int(self.settings.metadata_cache_ttl_seconds)
            await self.db.run_query(
                """
                INSERT INTO metadata_cache (movie_id, payload, expires_at, updated_at)
                VALUES (%s, %s::jsonb, NOW() + make_interval(secs => %s), NOW())
                ON CONFLICT (movie_id) DO UPDATE SET
                    payload = EXCLUDED.payload,
                    expires_at = EXCLUDED.expires_at,
                    updated_at = NOW();
                """,
                (movie_id, json.dumps(payload), ttl),
                fetch="none",
            )
        except Exception:
            pass

    @staticmethod
    def _extract_omdb_metadata(raw: dict[str, Any]) -> dict[str, Any]:
        return {
            "poster_url": _clean_omdb_value(raw.get("Poster")),
            "overview": _clean_omdb_value(raw.get("Plot")),
            "runtime": _parse_runtime(raw.get("Runtime")),
            "rating": _parse_rating(raw.get("imdbRating")),
            "vote_count": _parse_votes(raw.get("imdbVotes")),
            "source": "OMDb",
        }

    async def _fetch_from_omdb(
        self,
        *,
        imdb_id: str | None,
        title: str | None,
        year: int | None,
    ) -> dict[str, Any] | None:
        if not self.has_omdb_key or self._client is None:
            return None

        assert self.settings.omdb_api_key is not None
        api_key = self.settings.omdb_api_key.get_secret_value()

        params: dict[str, str] = {"apikey": api_key}
        lookup_label = ""
        if imdb_id:
            params["i"] = imdb_id
            lookup_label = f"imdb={imdb_id}"
        elif title:
            params["t"] = title
            if year:
                params["y"] = str(year)
            lookup_label = f"title={title!r}"
        else:
            return None

        async with self._semaphore:
            try:
                resp = await self._client.get(OMDB_API_BASE, params=params)
                if resp.status_code == 200:
                    payload = resp.json()
                    if str(payload.get("Response", "")).lower() == "false":
                        err_msg = str(payload.get("Error") or "Unknown OMDb error")
                        logger.warning("OMDb lookup unsuccessful (%s): %s", lookup_label, err_msg)
                        return None
                    return self._extract_omdb_metadata(payload)

                if resp.status_code in {401, 403}:
                    logger.error(
                        "OMDb authentication failed (%s, HTTP %s). Verify OMDB_API_KEY.",
                        lookup_label,
                        resp.status_code,
                    )
                    return None

                if resp.status_code == 429:
                    logger.warning("OMDb daily/rate limit reached (%s, HTTP 429).", lookup_label)
                    return None

                logger.warning(
                    "OMDb request failed (%s, HTTP %s).",
                    lookup_label,
                    resp.status_code,
                )
                return None
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                logger.warning(
                    "OMDb network/timeout error (%s, %s).",
                    lookup_label,
                    type(exc).__name__,
                )
                return None

    async def _fetch_from_fanart(self, imdb_id: str | None) -> str | None:
        if not self.has_fanart_key or not imdb_id or self._client is None:
            return None

        assert self.settings.fanart_api_key is not None
        api_key = self.settings.fanart_api_key.get_secret_value()

        async with self._semaphore:
            try:
                resp = await self._client.get(
                    f"{FANART_API_BASE}/movies/{imdb_id}",
                    params={"api_key": api_key},
                )
                if resp.status_code == 200:
                    payload = resp.json()
                    posters = payload.get("movieposter")
                    if isinstance(posters, list) and posters:
                        first_url = posters[0].get("url") if isinstance(posters[0], dict) else None
                        if isinstance(first_url, str) and first_url.strip():
                            return _rewrite_fanart_thumbnail(first_url.strip())
                    return None

                if resp.status_code in {401, 403}:
                    logger.error(
                        "Fanart.tv authentication failed for %s (HTTP %s). Verify FANART_API_KEY.",
                        imdb_id,
                        resp.status_code,
                    )
                    return None

                if resp.status_code != 404:
                    logger.warning(
                        "Fanart.tv request failed for %s (HTTP %s).",
                        imdb_id,
                        resp.status_code,
                    )
                return None
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                logger.warning(
                    "Fanart.tv network/timeout error for %s (%s).",
                    imdb_id,
                    type(exc).__name__,
                )
                return None

    async def get_movie_metadata(self, movie_record: dict[str, Any]) -> dict[str, Any] | None:
        movie_id = int(movie_record["movie_id"])
        cached = self._get_memory_cache(movie_id)
        if cached is not None:
            return cached

        db_cached = await self._get_db_cache(movie_id)
        if db_cached is not None:
            self._set_memory_cache(movie_id, db_cached)
            return db_cached

        if (not self.has_omdb_key and not self.has_fanart_key) or self._client is None:
            return None

        existing_future = self._inflight.get(movie_id)
        if existing_future is not None:
            return await asyncio.shield(existing_future)

        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any] | None] = loop.create_future()
        self._inflight[movie_id] = future

        imdb_id = format_imdb_id(movie_record.get("imdb_id"))
        title = movie_record.get("title")
        year = movie_record.get("year")

        try:
            omdb_task = self._fetch_from_omdb(imdb_id=imdb_id, title=title, year=year)
            fanart_task = self._fetch_from_fanart(imdb_id)
            omdb_data, fanart_poster = await asyncio.gather(omdb_task, fanart_task)

            if omdb_data is None and fanart_poster is None:
                if not future.done():
                    future.set_result(None)
                return None

            merged: dict[str, Any] = dict(omdb_data or {})
            if fanart_poster:
                merged["poster_url"] = fanart_poster
                merged["source"] = "Fanart.tv" if not omdb_data else "OMDb"

            self._set_memory_cache(movie_id, merged)
            await self._set_db_cache(movie_id, merged)
            if not future.done():
                future.set_result(merged)
            return merged
        except Exception as exc:
            if not future.done():
                future.set_result(None)
            logger.warning(
                "Metadata enrichment degraded for movie_id=%s (%s).",
                movie_id,
                type(exc).__name__,
            )
            return None
        finally:
            self._inflight.pop(movie_id, None)

    async def enrich_movie_dict(self, base_record: dict[str, Any]) -> dict[str, Any]:
        """Merge cached/proxied OMDb (+ optional Fanart.tv) fields without crashing."""
        enriched = dict(base_record)
        meta = await self.get_movie_metadata(base_record)
        if meta:
            enriched["poster_url"] = meta.get("poster_url")
            enriched["overview"] = meta.get("overview")
            enriched["runtime"] = meta.get("runtime")
            if meta.get("rating") is not None:
                enriched["rating"] = meta["rating"]
            if meta.get("vote_count") is not None:
                enriched["vote_count"] = meta["vote_count"]
            enriched["metadata_source"] = meta.get("source", "OMDb")
        else:
            enriched.setdefault("poster_url", None)
            enriched.setdefault("overview", None)
            enriched.setdefault("runtime", None)
            enriched.setdefault("metadata_source", "MovieLens")

        enriched.setdefault("backdrop_url", None)
        enriched.setdefault("trailer_url", None)
        return enriched

    async def enrich_many(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not records:
            return []
        return list(await asyncio.gather(*(self.enrich_movie_dict(r) for r in records)))
