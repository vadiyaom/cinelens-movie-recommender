"""
Offline v2 Rating Export Script for Collaborative Model Retraining.

Connects strictly over DATABASE_URL_DIRECT (SSL/TLS) to export user_ratings
into a MovieLens-compatible CSV without blocking live FastAPI request handlers.
Application user IDs are offset by +100_000_000 so they never collide with
MovieLens base dataset user IDs when passed to build_artifacts.py --extra-ratings.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.config import ensure_sslmode_url  # noqa: E402

APP_USER_ID_OFFSET = 100_000_000


def export_ratings(direct_url: str, output_csv: Path) -> int:
    if "-pooler" in direct_url:
        raise ValueError("Refusing bulk export over -pooler endpoint; use DATABASE_URL_DIRECT.")

    import psycopg

    safe_dsn = ensure_sslmode_url(direct_url)
    output_csv.parent.mkdir(parents=True, exist_ok=True)

    count = 0
    with psycopg.connect(safe_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT user_id, movie_id, rating, EXTRACT(EPOCH FROM updated_at)::BIGINT
                FROM user_ratings
                ORDER BY updated_at ASC;
                """
            )
            with output_csv.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["userId", "movieId", "rating", "timestamp"])
                for user_id, movie_id, rating, ts in cur:
                    writer.writerow([APP_USER_ID_OFFSET + int(user_id), int(movie_id), float(rating), int(ts)])
                    count += 1

    print(f"Exported {count} user ratings to {output_csv}")
    return count


def main() -> int:
    load_dotenv(BACKEND_ROOT / ".env", override=False)
    parser = argparse.ArgumentParser(description="Export Neon user_ratings for offline retraining.")
    parser.add_argument(
        "--output",
        type=Path,
        default=BACKEND_ROOT / "data" / "exported_user_ratings.csv",
    )
    args = parser.parse_args()

    direct_url = os.getenv("DATABASE_URL_DIRECT", "").strip()
    if not direct_url:
        print("ERROR: DATABASE_URL_DIRECT must be set in environment or .env.", file=sys.stderr)
        return 1

    export_ratings(direct_url, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
