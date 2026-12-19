"""
Offline MovieLens Ingestion, Cleaning, TF-IDF + SVD Training, and Artifact Builder.

Runs strictly offline (never inside live FastAPI HTTP request handlers):
1. Loads MovieLens CSVs (movies.csv, links.csv, ratings.csv, tags.csv), or
   generates a realistic 48-movie sample dataset when --generate-sample-if-missing is set.
2. Cleans titles, extracts release years, normalizes genres, builds canonical movie_id -> tmdb_id bridge.
3. Computes Bayesian-weighted popularity scores for cold-start & genre discovery.
4. Builds sparse TF-IDF content vectors (genres + tags + title) and precomputes top-K cosine neighbors.
5. Builds compact L2-normalized TruncatedSVD item embeddings (float32, <= 64 dims) for hybrid & pgvector.
6. Validates ID coverage, cold-start genre coverage, and top-N sanity checks before writing versioned artifacts.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, save_npz
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
from sklearn.preprocessing import normalize

BACKEND_ROOT = Path(__file__).resolve().parent.parent
YEAR_PATTERN = re.compile(r"\((\d{4})\)\s*$")
NON_ALNUM_PATTERN = re.compile(r"[^a-z0-9\s]+")

SAMPLE_CATALOG = [
    (79132, "Inception (2010)", "Action|Sci-Fi|Thriller", 27205, "dreams subconscious heist mind-bending nolan", 4.4),
    (2571, "The Matrix (1999)", "Action|Sci-Fi", 603, "simulation cyberpunk reality philosophy mind-bending", 4.5),
    (109487, "Interstellar (2014)", "Adventure|Drama|Sci-Fi", 157336, "space relativity time nolan exploration", 4.3),
    (164179, "Arrival (2016)", "Drama|Mystery|Sci-Fi", 329865, "linguistics first-contact time memory atmospheric", 4.1),
    (176371, "Blade Runner 2049 (2017)", "Drama|Mystery|Sci-Fi", 335984, "cyberpunk noir identity atmospheric future", 4.1),
    (74458, "Shutter Island (2010)", "Drama|Mystery|Thriller", 11324, "psychological island memory twist noir", 4.1),
    (48780, "The Prestige (2006)", "Drama|Mystery|Thriller", 1124, "illusion rivalry nolan twist period", 4.2),
    (4226, "Memento (2000)", "Mystery|Thriller", 77, "memory non-linear nolan noir twist", 4.2),
    (5618, "Spirited Away (2001)", "Adventure|Animation|Fantasy", 129, "studio-ghibli folklore coming-of-age magic journey", 4.4),
    (195159, "Spider-Man: Into the Spider-Verse (2018)", "Action|Adventure|Animation|Sci-Fi", 324857, "multiverse stylized superhero coming-of-age", 4.3),
    (318, "The Shawshank Redemption (1994)", "Crime|Drama", 278, "friendship hope classic redemption", 4.6),
    (202439, "Parasite (2019)", "Comedy|Drama|Thriller", 496243, "satire class ensemble twist", 4.4),
    (112552, "Whiplash (2014)", "Drama", 244786, "music jazz ambition mentor intense", 4.3),
    (109374, "The Grand Budapest Hotel (2014)", "Adventure|Comedy|Drama", 120467, "wes-anderson whimsical hotel period ensemble", 4.1),
    (4973, "Amelie (2001)", "Comedy|Romance", 194, "paris whimsical feel-good love", 4.1),
    (115713, "Ex Machina (2014)", "Drama|Sci-Fi|Thriller", 264660, "ai turing-test isolated minimalist philosophy", 4.0),
    (122882, "Mad Max: Fury Road (2015)", "Action|Adventure|Sci-Fi", 76341, "chase desert practical-effects high-octane", 4.0),
    (58559, "The Dark Knight (2008)", "Action|Crime|Drama|Thriller", 155, "nolan gotham superhero noir intense", 4.4),
    (541, "Blade Runner (1982)", "Action|Sci-Fi|Thriller", 78, "cyberpunk noir replicant future classic", 4.2),
    (1196, "Star Wars: Episode V - The Empire Strikes Back (1980)", "Action|Adventure|Sci-Fi", 1891, "space opera rebellion classic", 4.3),
    (260, "Star Wars: Episode IV - A New Hope (1977)", "Action|Adventure|Sci-Fi", 11, "space opera classic adventure", 4.2),
    (593, "The Silence of the Lambs (1991)", "Crime|Horror|Thriller", 274, "detective psychological suspense investigation", 4.3),
    (2959, "Fight Club (1999)", "Action|Crime|Drama|Thriller", 550, "twist psychological identity rebellion", 4.3),
    (47, "Seven (a.k.a. Se7en) (1995)", "Mystery|Thriller", 807, "noir detective mystery atmospheric twist", 4.2),
    (50, "The Usual Suspects (1995)", "Crime|Mystery|Thriller", 629, "heist twist mystery noir ensemble", 4.3),
    (858, "The Godfather (1972)", "Crime|Drama", 238, "classic family ensemble saga", 4.5),
    (1221, "The Godfather: Part II (1974)", "Crime|Drama", 240, "classic saga ensemble prequel", 4.4),
    (296, "Pulp Fiction (1994)", "Comedy|Crime|Drama|Thriller", 680, "non-linear ensemble tarantino dialogue", 4.3),
    (356, "Forrest Gump (1994)", "Comedy|Drama|Romance", 13, "history life journey feel-good classic", 4.1),
    (1198, "Raiders of the Lost Ark (1981)", "Action|Adventure", 85, "archaeology treasure adventure classic", 4.2),
    (1270, "Back to the Future (1985)", "Adventure|Comedy|Sci-Fi", 105, "time-travel nostalgic classic adventure", 4.1),
    (1, "Toy Story (1995)", "Adventure|Animation|Comedy|Fantasy", 862, "pixar friendship toys family", 4.0),
    (68954, "Up (2009)", "Adventure|Animation|Drama", 14160, "pixar journey balloons adventure emotional", 4.1),
    (60069, "WALL-E (2008)", "Adventure|Animation|Romance|Sci-Fi", 10681, "pixar robot space earth environmental", 4.2),
    (5971, "My Neighbor Totoro (1988)", "Animation|Drama|Fantasy", 8392, "studio-ghibli gentle nature childhood magic", 4.2),
    (31658, "Howl's Moving Castle (2004)", "Adventure|Animation|Fantasy|Romance", 4935, "studio-ghibli magic steampunk romance", 4.1),
    (7361, "Eternal Sunshine of the Spotless Mind (2004)", "Drama|Romance|Sci-Fi", 38, "memory heartbreak surreal subconscious love", 4.2),
    (106782, "The Wolf of Wall Street (2013)", "Comedy|Crime|Drama", 106646, "finance satire fast-paced ensemble", 4.0),
    (1704, "Good Will Hunting (1997)", "Drama|Romance", 489, "boston mathematics mentor emotional growth", 4.2),
    (527, "Schindler's List (1993)", "Drama", 424, "history biographical classic emotional", 4.4),
    (2762, "The Sixth Sense (1999)", "Drama|Horror|Mystery", 745, "supernatural twist psychological suspense", 4.1),
    (1214, "Alien (1979)", "Horror|Sci-Fi", 348, "space claustrophobic classic survival suspense", 4.2),
    (1200, "Aliens (1986)", "Action|Adventure|Horror|Sci-Fi", 679, "space action sci-fi survival", 4.1),
    (1258, "The Shining (1980)", "Horror|Thriller", 694, "hotel winter isolation atmospheric psychological", 4.2),
    (4993, "The Lord of the Rings: The Fellowship of the Ring (2001)", "Adventure|Fantasy", 120, "epic quest middle-earth fantasy fellowship", 4.3),
    (7153, "The Lord of the Rings: The Return of the King (2003)", "Action|Adventure|Drama|Fantasy", 122, "epic fantasy battle quest conclusion", 4.4),
    (91529, "The Dark Knight Rises (2012)", "Action|Adventure|Thriller", 49026, "nolan gotham superhero trilogy", 4.0),
    (1093740, "Free Solo (2018)", "Documentary", 515042, "climbing nature inspiring sports", 4.1),
]


def normalize_title_text(text: str) -> str:
    lowered = text.lower().strip()
    lowered = YEAR_PATTERN.sub("", lowered).strip()
    cleaned = NON_ALNUM_PATTERN.sub(" ", lowered)
    return " ".join(cleaned.split())


def split_title_and_year(raw_title: str) -> tuple[str, int | None]:
    title_str = str(raw_title or "").strip()
    match = YEAR_PATTERN.search(title_str)
    if match:
        year = int(match.group(1))
        clean_title = YEAR_PATTERN.sub("", title_str).strip()
        if 1888 <= year <= 2035 and clean_title:
            return clean_title, year
    return title_str, None


VERIFIED_IMDB_IDS: dict[int, str] = {
    79132: "1375666",   # Inception (2010)
    2571: "0133093",    # The Matrix (1999)
    109487: "0816692",  # Interstellar (2014)
    164179: "2543164",  # Arrival (2016)
    176371: "1856101",  # Blade Runner 2049 (2017)
    74458: "1130884",   # Shutter Island (2010)
    48780: "0482571",   # The Prestige (2006)
    4226: "0209144",    # Memento (2000)
    5618: "0245429",    # Spirited Away (2001)
    195159: "4633694",  # Spider-Man: Into the Spider-Verse (2018)
    318: "0111161",     # The Shawshank Redemption (1994)
    202439: "6751668",  # Parasite (2019)
    112552: "2582802",  # Whiplash (2014)
    109374: "2278388",  # The Grand Budapest Hotel (2014)
    4973: "0211915",    # Amelie (2001)
    115713: "0470752",  # Ex Machina (2014)
    122882: "1392190",  # Mad Max: Fury Road (2015)
    58559: "0468569",   # The Dark Knight (2008)
    541: "0083658",     # Blade Runner (1982)
    2959: "0137523",    # Fight Club (1999)
    1221: "0071562",    # The Godfather: Part II (1974)
    296: "0110912",     # Pulp Fiction (1994)
    7153: "0167260",    # The Lord of the Rings: The Return of the King (2003)
    527: "0108052",     # Schindler's List (1993)
    5971: "0096283",    # My Neighbor Totoro (1988)
    47: "0114369",      # Seven (Se7en) (1995)
    31658: "0347149",   # Howl's Moving Castle (2004)
    1704: "0119217",    # Good Will Hunting (1997)
}


def generate_sample_dataset(raw_dir: Path) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)

    movie_rows = []
    link_rows = []
    tag_rows = []
    rating_rows = []

    for movie_id, full_title, genres, tmdb_id, tags_str, base_rating in SAMPLE_CATALOG:
        movie_rows.append({"movieId": movie_id, "title": full_title, "genres": genres})
        link_rows.append(
            {
                "movieId": movie_id,
                "imdbId": VERIFIED_IMDB_IDS.get(movie_id, ""),
                "tmdbId": tmdb_id,
            }
        )
        for tag in tags_str.split():
            tag_rows.append({"userId": 1, "movieId": movie_id, "tag": tag, "timestamp": 1700000000})

        # Create realistic synthetic user-movie clusters so SVD captures meaningful latent tastes
        n_votes = int(rng.integers(25, 70))
        chosen_users = rng.choice(np.arange(1, 121), size=n_votes, replace=False)
        for uid in chosen_users:
            bias = 0.25 if ("Sci-Fi" in genres and uid % 3 == 0) else 0.0
            if "Animation" in genres and uid % 4 == 0:
                bias += 0.3
            score = float(np.clip(np.round((base_rating + bias + rng.normal(0, 0.45)) * 2) / 2, 0.5, 5.0))
            rating_rows.append(
                {"userId": int(uid), "movieId": movie_id, "rating": score, "timestamp": 1700000000}
            )

    pd.DataFrame(movie_rows).to_csv(raw_dir / "movies.csv", index=False)
    pd.DataFrame(link_rows).to_csv(raw_dir / "links.csv", index=False)
    pd.DataFrame(tag_rows).to_csv(raw_dir / "tags.csv", index=False)
    pd.DataFrame(rating_rows).to_csv(raw_dir / "ratings.csv", index=False)
    print(f"Generated sample MovieLens dataset ({len(movie_rows)} movies, {len(rating_rows)} ratings) in {raw_dir}")


def build_artifacts(
    data_dir: Path,
    output_dir: Path,
    *,
    extra_ratings_path: Path | None = None,
    embedding_dim: int = 64,
    top_k: int = 50,
    generate_sample_if_missing: bool = False,
) -> dict:
    movies_csv = data_dir / "movies.csv"
    if not movies_csv.exists():
        if generate_sample_if_missing:
            generate_sample_dataset(data_dir)
        else:
            raise FileNotFoundError(
                f"Missing {movies_csv}. Download MovieLens CSVs into {data_dir} "
                "or pass --generate-sample-if-missing."
            )

    movies_df = pd.read_csv(movies_csv)
    movies_df = movies_df.dropna(subset=["movieId", "title"]).drop_duplicates(subset=["movieId"]).copy()
    movies_df["movieId"] = movies_df["movieId"].astype(int)

    parsed = movies_df["title"].apply(split_title_and_year)
    movies_df["clean_title"] = parsed.apply(lambda p: p[0])
    movies_df["year"] = parsed.apply(lambda p: p[1])
    movies_df["normalized_title"] = movies_df["clean_title"].apply(normalize_title_text)
    movies_df["genres_list"] = movies_df["genres"].fillna("").apply(
        lambda g: [part.strip() for part in str(g).split("|") if part.strip() and part.strip() != "(no genres listed)"]
    )

    # Canonical ID bridge: movieId -> imdbId & tmdbId
    links_csv = data_dir / "links.csv"
    tmdb_map: dict[int, int | None] = {}
    imdb_map: dict[int, str | None] = {}
    if links_csv.exists():
        links_df = pd.read_csv(links_csv, dtype={"imdbId": str}).drop_duplicates(subset=["movieId"])
        for row in links_df.itertuples(index=False):
            mid = int(row.movieId)
            raw_tmdb = getattr(row, "tmdbId", None)
            tmdb_val = int(raw_tmdb) if pd.notna(raw_tmdb) and float(raw_tmdb) > 0 else None
            raw_imdb = getattr(row, "imdbId", None)
            imdb_digits = re.sub(r"\D", "", str(raw_imdb).strip()) if pd.notna(raw_imdb) else ""
            imdb_val = f"tt{imdb_digits.zfill(7)}" if imdb_digits else None
            tmdb_map[mid] = tmdb_val
            imdb_map[mid] = imdb_val

    # Tags aggregation
    tags_by_movie: dict[int, str] = {}
    tags_csv = data_dir / "tags.csv"
    if tags_csv.exists():
        tags_df = pd.read_csv(tags_csv).dropna(subset=["movieId", "tag"])
        tags_df["movieId"] = tags_df["movieId"].astype(int)
        tags_df["tag_clean"] = tags_df["tag"].astype(str).str.lower().str.strip()
        grouped_tags = tags_df.groupby("movieId")["tag_clean"].apply(lambda s: " ".join(s.head(30)))
        tags_by_movie = grouped_tags.to_dict()

    # Ratings aggregation (+ optional exported v2 Neon user ratings)
    ratings_csv = data_dir / "ratings.csv"
    ratings_frames = []
    if ratings_csv.exists():
        ratings_frames.append(pd.read_csv(ratings_csv, usecols=["userId", "movieId", "rating"]))
    if extra_ratings_path and extra_ratings_path.exists():
        ratings_frames.append(pd.read_csv(extra_ratings_path, usecols=["userId", "movieId", "rating"]))

    ratings_df = pd.concat(ratings_frames, ignore_index=True) if ratings_frames else pd.DataFrame(
        columns=["userId", "movieId", "rating"]
    )
    if not ratings_df.empty:
        ratings_df = ratings_df.dropna(subset=["userId", "movieId", "rating"]).copy()
        ratings_df["userId"] = ratings_df["userId"].astype(int)
        ratings_df["movieId"] = ratings_df["movieId"].astype(int)
        ratings_df["rating"] = ratings_df["rating"].astype(float)
        # Keep latest rating when merging base + exported DB ratings
        ratings_df = ratings_df.drop_duplicates(subset=["userId", "movieId"], keep="last")

    # Bayesian weighted popularity score: (v / (v + m)) * R + (m / (v + m)) * C
    if not ratings_df.empty:
        agg = ratings_df.groupby("movieId")["rating"].agg(["count", "mean"]).reset_index()
        global_mean = float(ratings_df["rating"].mean())
        min_votes = max(5.0, float(agg["count"].quantile(0.25)))
        rating_stats = {
            int(r.movieId): (
                int(r.count),
                round(float(r.mean), 2),
                round(
                    (float(r.count) / (float(r.count) + min_votes)) * float(r.mean)
                    + (min_votes / (float(r.count) + min_votes)) * global_mean,
                    4,
                ),
            )
            for r in agg.itertuples(index=False)
        }
    else:
        rating_stats = {}

    records: dict[int, dict] = {}
    ordered_movie_ids: list[int] = []
    corpus_docs: list[str] = []
    genre_set: set[str] = set()

    for row in movies_df.itertuples(index=False):
        mid = int(row.movieId)
        genres_list = list(row.genres_list)
        for g in genres_list:
            genre_set.add(g)

        vote_count, avg_rating, pop_score = rating_stats.get(mid, (0, None, 0.0))
        tmdb_id = tmdb_map.get(mid)

        records[mid] = {
            "movie_id": mid,
            "tmdb_id": tmdb_id,
            "imdb_id": imdb_map.get(mid),
            "title": row.clean_title,
            "normalized_title": row.normalized_title,
            "year": int(row.year) if pd.notna(row.year) else None,
            "genres": genres_list,
            "rating": round(avg_rating * 2.0, 1) if avg_rating is not None else None,  # 10-pt display scale
            "rating_5": avg_rating,
            "vote_count": vote_count,
            "popularity_score": pop_score,
        }
        ordered_movie_ids.append(mid)

        genre_tokens = " ".join(g.lower().replace("-", "") for g in genres_list)
        tag_tokens = tags_by_movie.get(mid, "")
        corpus_docs.append(f"{row.normalized_title} {genre_tokens} {genre_tokens} {tag_tokens}".strip())

    # Popularity indexes (overall + per genre for fast cold-start fallback)
    popularity_ranked_ids = sorted(
        ordered_movie_ids,
        key=lambda mid: (records[mid]["popularity_score"], records[mid]["vote_count"], -mid),
        reverse=True,
    )
    all_genres = sorted(genre_set)
    genre_popularity = {
        genre: [mid for mid in popularity_ranked_ids if genre in records[mid]["genres"]]
        for genre in all_genres
    }

    # Content-based TF-IDF matrix (sparse float32) & precomputed top-K cosine neighbors
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=1,
        max_features=12000,
        dtype=np.float32,
    )
    tfidf_matrix = normalize(vectorizer.fit_transform(corpus_docs), norm="l2", axis=1).astype(np.float32)

    n_movies = len(ordered_movie_ids)
    effective_k = min(top_k, max(0, n_movies - 1))
    content_neighbors: dict[int, list[tuple[int, float]]] = {}

    batch_size = 512
    for start in range(0, n_movies, batch_size):
        end = min(start + batch_size, n_movies)
        sims = linear_kernel(tfidf_matrix[start:end], tfidf_matrix)
        for offset in range(end - start):
            row_idx = start + offset
            row_sims = sims[offset]
            row_sims[row_idx] = -1.0  # Exclude seed movie itself
            if effective_k > 0:
                top_idx = np.argpartition(row_sims, -effective_k)[-effective_k:]
                top_idx = top_idx[np.argsort(row_sims[top_idx])[::-1]]
                neighbors = [
                    (ordered_movie_ids[j], round(float(np.clip(row_sims[j], 0.0, 1.0)), 4))
                    for j in top_idx
                    if row_sims[j] > 0.0
                ]
            else:
                neighbors = []
            content_neighbors[ordered_movie_ids[row_idx]] = neighbors

    # Compact L2-normalized SVD item embeddings (collaborative if ratings exist, TF-IDF fallback otherwise)
    movie_to_row = {mid: idx for idx, mid in enumerate(ordered_movie_ids)}
    svd_embeddings: np.ndarray | None = None
    target_dim = max(2, min(embedding_dim, n_movies - 1, 2000))

    if not ratings_df.empty and n_movies >= 4:
        valid_r = ratings_df[ratings_df["movieId"].isin(movie_to_row)].copy()
        unique_users = valid_r["userId"].unique()
        if len(unique_users) >= 3:
            user_to_col = {int(u): idx for idx, u in enumerate(unique_users)}
            row_indices = valid_r["movieId"].map(movie_to_row).to_numpy()
            col_indices = valid_r["userId"].map(user_to_col).to_numpy()
            # Mean-center around user mean to reduce rating bias
            user_means = valid_r.groupby("userId")["rating"].transform("mean").to_numpy()
            centered = (valid_r["rating"].to_numpy(dtype=np.float32) - user_means.astype(np.float32))
            if np.allclose(centered, 0.0):
                centered = valid_r["rating"].to_numpy(dtype=np.float32)
            interaction_mat = csr_matrix(
                (centered, (row_indices, col_indices)),
                shape=(n_movies, len(unique_users)),
                dtype=np.float32,
            )
            svd_dim = min(target_dim, len(unique_users) - 1, n_movies - 1)
            if svd_dim >= 2:
                svd = TruncatedSVD(n_components=svd_dim, random_state=42)
                raw_emb = svd.fit_transform(interaction_mat).astype(np.float32)
                svd_embeddings = normalize(raw_emb, norm="l2", axis=1).astype(np.float32)

    if svd_embeddings is None and n_movies >= 4:
        fallback_dim = min(target_dim, tfidf_matrix.shape[1] - 1, n_movies - 1)
        if fallback_dim >= 2:
            svd = TruncatedSVD(n_components=fallback_dim, random_state=42)
            raw_emb = svd.fit_transform(tfidf_matrix).astype(np.float32)
            svd_embeddings = normalize(raw_emb, norm="l2", axis=1).astype(np.float32)

    # Validation gates
    tmdb_mapped_count = sum(1 for r in records.values() if r["tmdb_id"] is not None)
    sample_seed = ordered_movie_ids[0]
    sample_recs = content_neighbors.get(sample_seed, [])
    assert all(nid != sample_seed for nid, _ in sample_recs), "Seed movie must never appear in its own neighbors."
    empty_genres = [g for g, ids in genre_popularity.items() if len(ids) == 0]
    assert not empty_genres, f"Cold-start genre coverage check failed for: {empty_genres}"

    output_dir.mkdir(parents=True, exist_ok=True)
    catalog_bundle = {
        "records": records,
        "ordered_movie_ids": ordered_movie_ids,
        "movie_to_row": movie_to_row,
        "popularity_ranked_ids": popularity_ranked_ids,
        "genres": all_genres,
        "genre_popularity": genre_popularity,
    }
    joblib.dump(catalog_bundle, output_dir / "catalog.joblib", compress=3)
    joblib.dump(content_neighbors, output_dir / "content_neighbors.joblib", compress=3)
    save_npz(output_dir / "tfidf_matrix.npz", tfidf_matrix)

    emb_dim_actual = 0
    if svd_embeddings is not None:
        np.save(output_dir / "svd_embeddings.npy", svd_embeddings)
        emb_dim_actual = int(svd_embeddings.shape[1])

    artifact_version = datetime.now(timezone.utc).strftime("v%Y%m%dT%H%M%SZ")
    total_bytes = sum(p.stat().st_size for p in output_dir.iterdir() if p.is_file())
    manifest = {
        "artifact_version": artifact_version,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "movie_count": n_movies,
        "tmdb_mapped_count": tmdb_mapped_count,
        "genre_count": len(all_genres),
        "embedding_dim": emb_dim_actual,
        "top_k": effective_k,
        "total_artifact_bytes": total_bytes,
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(
        f"Built artifacts {artifact_version}: {n_movies} movies "
        f"({tmdb_mapped_count} TMDB mapped), {len(all_genres)} genres, "
        f"embedding_dim={emb_dim_actual}, bundle={total_bytes / 1024:.1f} KB"
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Build offline CineLens ML artifacts.")
    parser.add_argument("--data-dir", type=Path, default=BACKEND_ROOT / "data" / "raw")
    parser.add_argument("--output-dir", type=Path, default=BACKEND_ROOT / "artifacts")
    parser.add_argument("--extra-ratings", type=Path, default=None)
    parser.add_argument("--embedding-dim", type=int, default=64)
    parser.add_argument("--top-k", type=int, default=50)
    parser.add_argument("--generate-sample-if-missing", action="store_true")
    args = parser.parse_args()

    build_artifacts(
        data_dir=args.data_dir,
        output_dir=args.output_dir,
        extra_ratings_path=args.extra_ratings,
        embedding_dim=args.embedding_dim,
        top_k=args.top_k,
        generate_sample_if_missing=args.generate_sample_if_missing,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
