"""
Offline Neon PostgreSQL Direct-Connection Initializer & Bulk Loader.

Connects strictly over DATABASE_URL_DIRECT (non-pooled hostname, SSL/TLS)
to apply sql/schema.sql, optionally enable pg_trgm/pgvector extensions & indexes,
bulk-load compact serving catalogs and embeddings from artifacts/, and report
current database size relative to Neon's 1 GB free-tier cap.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import joblib
import numpy as np
from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.config import ensure_sslmode_url  # noqa: E402


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def init_database(
    *,
    direct_url: str,
    artifacts_dir: Path,
    enable_pg_trgm: bool,
    enable_pgvector: bool,
    vector_type: str,
) -> None:
    if "-pooler" in direct_url:
        raise ValueError(
            "Refusing to run DDL/migrations/index builds over -pooler endpoint. "
            "Use DATABASE_URL_DIRECT (non-pooled hostname)."
        )

    import psycopg

    safe_dsn = ensure_sslmode_url(direct_url)
    schema_sql = (BACKEND_ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")

    catalog = joblib.load(artifacts_dir / "catalog.joblib")
    manifest = json.loads((artifacts_dir / "manifest.json").read_text(encoding="utf-8"))
    emb_path = artifacts_dir / "svd_embeddings.npy"
    embeddings = np.load(emb_path) if emb_path.exists() else None
    emb_dim = int(embeddings.shape[1]) if embeddings is not None else 0

    if enable_pgvector and embeddings is not None:
        max_dim = 4000 if vector_type == "halfvec" else 2000
        if emb_dim > max_dim:
            raise ValueError(
                f"Embedding dim {emb_dim} exceeds pgvector {vector_type} limit ({max_dim})."
            )

    with psycopg.connect(safe_dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)

            if enable_pg_trgm:
                cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_movies_title_trgm "
                    "ON movies USING GIN (title gin_trgm_ops);"
                )

            if enable_pgvector and embeddings is not None and emb_dim > 0:
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                ops_class = "halfvec_cosine_ops" if vector_type == "halfvec" else "vector_cosine_ops"
                cur.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS movie_embeddings (
                        movie_id BIGINT PRIMARY KEY REFERENCES movies(movie_id) ON DELETE CASCADE,
                        embedding {vector_type}({emb_dim}) NOT NULL
                    );
                    """
                )
                cur.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_movie_embeddings_hnsw "
                    f"ON movie_embeddings USING hnsw (embedding {ops_class});"
                )

            # Bulk upsert compact catalog + ID links
            records: dict[int, dict] = catalog["records"]
            ordered_ids: list[int] = catalog["ordered_movie_ids"]

            movie_rows = [
                (
                    records[mid]["movie_id"],
                    records[mid]["title"],
                    records[mid]["normalized_title"],
                    records[mid]["year"],
                    records[mid]["genres"],
                    records[mid]["popularity_score"],
                    records[mid]["rating"],
                    records[mid]["vote_count"],
                )
                for mid in ordered_ids
            ]
            cur.executemany(
                """
                INSERT INTO movies (
                    movie_id, title, normalized_title, release_year,
                    genres, popularity_score, vote_average, vote_count
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (movie_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    normalized_title = EXCLUDED.normalized_title,
                    release_year = EXCLUDED.release_year,
                    genres = EXCLUDED.genres,
                    popularity_score = EXCLUDED.popularity_score,
                    vote_average = EXCLUDED.vote_average,
                    vote_count = EXCLUDED.vote_count,
                    updated_at = NOW();
                """,
                movie_rows,
            )

            link_rows = [
                (records[mid]["movie_id"], records[mid]["imdb_id"], records[mid]["tmdb_id"])
                for mid in ordered_ids
            ]
            cur.executemany(
                """
                INSERT INTO movie_links (movie_id, imdb_id, tmdb_id)
                VALUES (%s, %s, %s)
                ON CONFLICT (movie_id) DO UPDATE SET
                    imdb_id = EXCLUDED.imdb_id,
                    tmdb_id = EXCLUDED.tmdb_id;
                """,
                link_rows,
            )

            if enable_pgvector and embeddings is not None and emb_dim > 0:
                emb_rows = [
                    (
                        int(mid),
                        "[" + ",".join(f"{val:.6f}" for val in embeddings[idx].tolist()) + "]",
                    )
                    for idx, mid in enumerate(ordered_ids)
                ]
                cur.executemany(
                    f"""
                    INSERT INTO movie_embeddings (movie_id, embedding)
                    VALUES (%s, %s::{vector_type})
                    ON CONFLICT (movie_id) DO UPDATE SET
                        embedding = EXCLUDED.embedding;
                    """,
                    emb_rows,
                )

            cur.execute("SELECT pg_database_size(current_database());")
            db_bytes = int(cur.fetchone()[0])

        conn.commit()

    db_mb = db_bytes / (1024 * 1024)
    print(
        f"Initialized Neon DB ({manifest['movie_count']} movies, "
        f"pg_trgm={enable_pg_trgm}, pgvector={enable_pgvector}). "
        f"Database size: {db_mb:.2f} MB / 1024 MB free-tier cap."
    )


def main() -> int:
    load_dotenv(BACKEND_ROOT / ".env", override=False)
    parser = argparse.ArgumentParser(description="Initialize Neon PostgreSQL schema & load catalog.")
    parser.add_argument("--artifacts-dir", type=Path, default=BACKEND_ROOT / "artifacts")
    parser.add_argument(
        "--enable-pg-trgm",
        action="store_true",
        default=_parse_bool(os.getenv("ENABLE_PG_TRGM"), False),
    )
    parser.add_argument(
        "--enable-pgvector",
        action="store_true",
        default=_parse_bool(os.getenv("ENABLE_PGVECTOR"), False),
    )
    parser.add_argument(
        "--vector-type",
        choices=["halfvec", "vector"],
        default="halfvec",
        help="Use halfvec (preferred for 1 GB Neon free tier) or single-precision vector.",
    )
    args = parser.parse_args()

    direct_url = os.getenv("DATABASE_URL_DIRECT", "").strip()
    if not direct_url:
        print("ERROR: DATABASE_URL_DIRECT must be set in environment or .env.", file=sys.stderr)
        return 1

    init_database(
        direct_url=direct_url,
        artifacts_dir=args.artifacts_dir,
        enable_pg_trgm=args.enable_pg_trgm,
        enable_pgvector=args.enable_pgvector,
        vector_type=args.vector_type,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
