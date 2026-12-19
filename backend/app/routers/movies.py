from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, status

from app.schemas import (
    AttributionInfo,
    GenresResponse,
    MovieCard,
    MovieDetailResponse,
    PopularMoviesResponse,
    RecommendationItem,
    RecommendationResponse,
    SearchResponse,
    SearchResultItem,
)

router = APIRouter(prefix="/api/v1", tags=["movies"])


def _to_movie_card(item: dict) -> MovieCard:
    return MovieCard(
        movie_id=item["movie_id"],
        tmdb_id=item.get("tmdb_id"),
        title=item["title"],
        year=item.get("year"),
        genres=item.get("genres", []),
        poster_url=item.get("poster_url"),
        rating=item.get("rating"),
        vote_count=item.get("vote_count", 0),
    )


@router.get("/genres", response_model=GenresResponse)
async def list_genres(request: Request) -> GenresResponse:
    recommender = request.app.state.recommender
    return GenresResponse(genres=recommender.get_genres())


@router.get("/movies/popular", response_model=PopularMoviesResponse)
async def list_popular_movies(
    request: Request,
    genre: str | None = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1, le=500),
    limit: int = Query(default=24, ge=1, le=50),
) -> PopularMoviesResponse:
    recommender = request.app.state.recommender
    metadata = request.app.state.metadata

    raw_items, total = recommender.get_popular(genre=genre, page=page, limit=limit)
    enriched = await metadata.enrich_many(raw_items)
    return PopularMoviesResponse(
        items=[_to_movie_card(item) for item in enriched],
        page=page,
        limit=limit,
        total=total,
        mode="popularity",
    )


@router.get("/movies/search", response_model=SearchResponse)
async def search_movies(
    request: Request,
    q: str = Query(..., min_length=1, max_length=120),
    limit: int = Query(default=8, ge=1, le=20),
) -> SearchResponse:
    cleaned = q.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query parameter 'q' must not be empty.",
        )

    search_service = request.app.state.search
    metadata = request.app.state.metadata

    engine_used, raw_results = await search_service.search(cleaned, limit=limit)
    enriched = await metadata.enrich_many(raw_results)

    return SearchResponse(
        query=cleaned,
        search_engine=engine_used,  # type: ignore[arg-type]
        results=[
            SearchResultItem(
                movie_id=item["movie_id"],
                tmdb_id=item.get("tmdb_id"),
                title=item["title"],
                year=item.get("year"),
                genres=item.get("genres", []),
                poster_url=item.get("poster_url"),
                rating=item.get("rating"),
                vote_count=item.get("vote_count", 0),
                match_score=item.get("match_score", 0.0),
            )
            for item in enriched
        ],
    )


@router.get("/movies/{movie_id}", response_model=MovieDetailResponse)
async def get_movie_detail(request: Request, movie_id: int) -> MovieDetailResponse:
    recommender = request.app.state.recommender
    metadata = request.app.state.metadata

    base = recommender.get_movie(movie_id)
    if base is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Movie {movie_id} was not found.",
        )

    enriched = await metadata.enrich_movie_dict(base)
    return MovieDetailResponse(
        movie_id=enriched["movie_id"],
        tmdb_id=enriched.get("tmdb_id"),
        title=enriched["title"],
        year=enriched.get("year"),
        genres=enriched.get("genres", []),
        poster_url=enriched.get("poster_url"),
        backdrop_url=enriched.get("backdrop_url"),
        overview=enriched.get("overview"),
        runtime=enriched.get("runtime"),
        rating=enriched.get("rating"),
        vote_count=enriched.get("vote_count", 0),
        trailer_url=enriched.get("trailer_url"),
        attribution=AttributionInfo(
            source=enriched.get("metadata_source", "MovieLens")  # type: ignore[arg-type]
        ),
    )


@router.get("/movies/{movie_id}/recommendations", response_model=RecommendationResponse)
async def get_movie_recommendations(
    request: Request,
    movie_id: int,
    mode: Literal["content", "hybrid", "vector"] = Query(default="content"),
    limit: int = Query(default=18, ge=1, le=40),
) -> RecommendationResponse:
    recommender = request.app.state.recommender
    metadata = request.app.state.metadata

    base, mode_used, fallback_applied, raw_results = await recommender.recommend_for_movie(
        movie_id,
        mode=mode,
        limit=limit,
    )
    if base is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Movie {movie_id} was not found.",
        )

    enriched_all = await metadata.enrich_many([base, *raw_results])
    enriched_base = enriched_all[0]
    enriched_recs = enriched_all[1:]

    return RecommendationResponse(
        base_movie=_to_movie_card(enriched_base),
        mode_used=mode_used,  # type: ignore[arg-type]
        fallback_applied=fallback_applied,
        results=[
            RecommendationItem(
                movie_id=item["movie_id"],
                tmdb_id=item.get("tmdb_id"),
                title=item["title"],
                year=item.get("year"),
                genres=item.get("genres", []),
                poster_url=item.get("poster_url"),
                rating=item.get("rating"),
                vote_count=item.get("vote_count", 0),
                similarity_score=item.get("similarity_score", 0.0),
                match_reason=item.get("match_reason"),
            )
            for item in enriched_recs
        ],
    )
