from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


OMDB_ATTRIBUTION_NOTICE = (
    "Movie metadata and poster artwork powered by the OMDb API "
    "(with optional artwork via Fanart.tv) and MovieLens."
)


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class AttributionInfo(BaseModel):
    source: Literal["OMDb", "Fanart.tv", "MovieLens"] = "OMDb"
    non_commercial_only: bool = True
    notice: str = OMDB_ATTRIBUTION_NOTICE


class FeatureStatus(BaseModel):
    db_enabled: bool = False
    pg_trgm: bool = False
    pgvector: bool = False
    auth: bool = False


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    artifacts_loaded: bool
    artifact_version: str | None = None
    movie_count: int = 0
    db_status: Literal["disabled", "skipped", "ok", "unavailable"] = "disabled"
    features: FeatureStatus


class GenresResponse(BaseModel):
    genres: list[str]


class MovieCard(BaseModel):
    movie_id: int
    tmdb_id: int | None = None
    title: str
    year: int | None = None
    genres: list[str] = Field(default_factory=list)
    poster_url: str | None = None
    rating: float | None = None
    vote_count: int = 0


class SearchResultItem(MovieCard):
    match_score: float = Field(ge=0.0, le=1.0)


class RecommendationItem(MovieCard):
    similarity_score: float = Field(ge=0.0, le=1.0)
    match_reason: str | None = None


class PopularMoviesResponse(BaseModel):
    items: list[MovieCard]
    page: int
    limit: int
    total: int
    mode: Literal["popularity"] = "popularity"


class SearchResponse(BaseModel):
    query: str
    search_engine: Literal["pg_trgm", "local"]
    results: list[SearchResultItem]


class MovieDetailResponse(MovieCard):
    overview: str | None = None
    runtime: int | None = None
    backdrop_url: str | None = None
    trailer_url: str | None = None
    attribution: AttributionInfo = Field(default_factory=AttributionInfo)
    user_rating: int | None = Field(default=None, ge=1, le=5)
    in_watchlist: bool | None = None


class RecommendationResponse(BaseModel):
    base_movie: MovieCard
    mode_used: Literal["content", "hybrid", "vector", "popularity"]
    fallback_applied: bool = False
    results: list[RecommendationItem]


# ==============================================================================
# v2 Auth & Personalization Schemas (Mounted only when ENABLE_AUTH=true)
# ==============================================================================

class RegisterRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    email: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class RatingRequest(BaseModel):
    rating: int = Field(ge=1, le=5)


class RatingOut(BaseModel):
    movie_id: int
    rating: int | None = None
    updated_at: str | None = None


class WatchlistItemOut(BaseModel):
    movie_id: int
    in_watchlist: bool


class WatchlistCollectionResponse(BaseModel):
    items: list[MovieCard]


class UserRecommendationsResponse(BaseModel):
    mode_used: Literal["hybrid", "vector", "popularity"]
    fallback_applied: bool = False
    results: list[RecommendationItem]
