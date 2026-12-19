-- ============================================================================
-- CineLens Neon Serverless PostgreSQL Schema (Free-Tier 1 GB Budget)
-- Execute ONLY via DATABASE_URL_DIRECT (never via -pooler transaction mode).
-- Storage discipline: store compact serving catalogs, IDs, interactions, and
-- compact halfvec/vector embeddings only—NEVER raw MovieLens 20M rating logs.
-- ============================================================================

-- Core movie catalog (compact serving metadata; MovieLens movie_id is canonical key)
CREATE TABLE IF NOT EXISTS movies (
    movie_id BIGINT PRIMARY KEY,
    title TEXT NOT NULL,
    normalized_title TEXT NOT NULL,
    release_year INTEGER,
    genres TEXT[] NOT NULL DEFAULT '{}',
    overview TEXT,
    runtime_minutes INTEGER,
    popularity_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    vote_average DOUBLE PRECISION,
    vote_count INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_movies_popularity
    ON movies (popularity_score DESC, movie_id ASC);

CREATE INDEX IF NOT EXISTS idx_movies_genres_gin
    ON movies USING GIN (genres);

CREATE INDEX IF NOT EXISTS idx_movies_normalized_title
    ON movies (normalized_title);

-- Canonical MovieLens -> TMDB / IMDb ID bridge
CREATE TABLE IF NOT EXISTS movie_links (
    movie_id BIGINT PRIMARY KEY REFERENCES movies(movie_id) ON DELETE CASCADE,
    imdb_id TEXT,
    tmdb_id BIGINT
);

CREATE INDEX IF NOT EXISTS idx_movie_links_tmdb_id
    ON movie_links (tmdb_id)
    WHERE tmdb_id IS NOT NULL;

-- v2 Authenticated users (Argon2id hashes only)
CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(64) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- v2 Explicit user movie ratings (exported offline via direct URL for SVD retraining)
CREATE TABLE IF NOT EXISTS user_ratings (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    movie_id BIGINT NOT NULL REFERENCES movies(movie_id) ON DELETE CASCADE,
    rating SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, movie_id)
);

CREATE INDEX IF NOT EXISTS idx_user_ratings_movie
    ON user_ratings (movie_id);

-- v2 User watchlist entries
CREATE TABLE IF NOT EXISTS user_watchlist (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    movie_id BIGINT NOT NULL REFERENCES movies(movie_id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, movie_id)
);

-- Optional persistent OMDb/Fanart metadata cache (bounded by TTL; protects 1k/day quota)
CREATE TABLE IF NOT EXISTS metadata_cache (
    movie_id BIGINT PRIMARY KEY REFERENCES movies(movie_id) ON DELETE CASCADE,
    payload JSONB NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_metadata_cache_expires
    ON metadata_cache (expires_at);

-- ============================================================================
-- Optional Extension Blocks (Activated selectively by scripts/init_db.py)
-- ============================================================================
-- [PG_TRGM]
-- CREATE EXTENSION IF NOT EXISTS pg_trgm;
-- CREATE INDEX IF NOT EXISTS idx_movies_title_trgm
--     ON movies USING GIN (title gin_trgm_ops);
--
-- [PGVECTOR]
-- Dimension & precision governance:
--   - single-precision vector: max 2,000 dims
--   - half-precision halfvec:  max 4,000 dims (preferred to protect 1 GB storage cap)
-- Adjust embedding dimension (default 64) to match scripts/build_artifacts.py.
-- CREATE EXTENSION IF NOT EXISTS vector;
-- CREATE TABLE IF NOT EXISTS movie_embeddings (
--     movie_id BIGINT PRIMARY KEY REFERENCES movies(movie_id) ON DELETE CASCADE,
--     embedding halfvec(64) NOT NULL
-- );
-- CREATE INDEX IF NOT EXISTS idx_movie_embeddings_hnsw
--     ON movie_embeddings USING hnsw (embedding halfvec_cosine_ops);
