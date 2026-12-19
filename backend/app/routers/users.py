from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.config import Settings, get_settings
from app.schemas import (
    AuthResponse,
    LoginRequest,
    RatingOut,
    RatingRequest,
    RecommendationItem,
    RegisterRequest,
    UserOut,
    UserRecommendationsResponse,
    WatchlistCollectionResponse,
    WatchlistItemOut,
)
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.routers.movies import _to_movie_card

router = APIRouter(prefix="/api/v1", tags=["auth-and-users"])


def _require_db(request: Request):
    db = request.app.state.db
    if not db.is_connected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Neon PostgreSQL database is unavailable.",
        )
    return db


def _require_movie(request: Request, movie_id: int) -> None:
    if request.app.state.recommender.get_movie(movie_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Movie {movie_id} was not found.",
        )


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: RegisterRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    db = _require_db(request)
    clean_email = payload.email.strip().lower()
    clean_username = payload.username.strip()

    existing = await db.run_query(
        "SELECT id FROM users WHERE email = %s;",
        (clean_email,),
        fetch="one",
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists.",
        )

    pw_hash = hash_password(payload.password)
    row = await db.run_query(
        """
        INSERT INTO users (username, email, password_hash)
        VALUES (%s, %s, %s)
        RETURNING id, username, email;
        """,
        (clean_username, clean_email, pw_hash),
        fetch="one",
    )
    token = create_access_token(int(row["id"]), row["email"], settings)
    return AuthResponse(
        access_token=token,
        user=UserOut(id=int(row["id"]), username=row["username"], email=row["email"]),
    )


@router.post("/auth/login", response_model=AuthResponse)
async def login_user(
    payload: LoginRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    db = _require_db(request)
    clean_email = payload.email.strip().lower()

    row = await db.run_query(
        "SELECT id, username, email, password_hash FROM users WHERE email = %s;",
        (clean_email,),
        fetch="one",
    )
    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(int(row["id"]), row["email"], settings)
    return AuthResponse(
        access_token=token,
        user=UserOut(id=int(row["id"]), username=row["username"], email=row["email"]),
    )


@router.get("/auth/me", response_model=UserOut)
async def get_me(current_user: dict = Depends(get_current_user)) -> UserOut:
    return UserOut(**current_user)


@router.get("/users/me/watchlist", response_model=WatchlistCollectionResponse)
async def get_watchlist(
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> WatchlistCollectionResponse:
    db = _require_db(request)
    recommender = request.app.state.recommender
    metadata = request.app.state.metadata

    rows = await db.run_query(
        """
        SELECT movie_id
        FROM user_watchlist
        WHERE user_id = %s
        ORDER BY created_at DESC;
        """,
        (current_user["id"],),
        fetch="all",
    )
    movies = []
    for row in rows or []:
        rec = recommender.get_movie(int(row["movie_id"]))
        if rec is not None:
            movies.append(rec)

    enriched = await metadata.enrich_many(movies)
    return WatchlistCollectionResponse(items=[_to_movie_card(m) for m in enriched])


@router.get("/users/me/watchlist/{movie_id}", response_model=WatchlistItemOut)
async def get_watchlist_status(
    movie_id: int,
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> WatchlistItemOut:
    db = _require_db(request)
    _require_movie(request, movie_id)

    row = await db.run_query(
        "SELECT 1 AS present FROM user_watchlist WHERE user_id = %s AND movie_id = %s;",
        (current_user["id"], movie_id),
        fetch="one",
    )
    return WatchlistItemOut(movie_id=movie_id, in_watchlist=bool(row))


@router.put("/users/me/watchlist/{movie_id}", response_model=WatchlistItemOut)
async def add_watchlist_item(
    movie_id: int,
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> WatchlistItemOut:
    db = _require_db(request)
    _require_movie(request, movie_id)

    await db.run_query(
        """
        INSERT INTO user_watchlist (user_id, movie_id)
        VALUES (%s, %s)
        ON CONFLICT (user_id, movie_id) DO NOTHING;
        """,
        (current_user["id"], movie_id),
        fetch="none",
    )
    return WatchlistItemOut(movie_id=movie_id, in_watchlist=True)


@router.delete("/users/me/watchlist/{movie_id}", response_model=WatchlistItemOut)
async def remove_watchlist_item(
    movie_id: int,
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> WatchlistItemOut:
    db = _require_db(request)
    _require_movie(request, movie_id)

    await db.run_query(
        "DELETE FROM user_watchlist WHERE user_id = %s AND movie_id = %s;",
        (current_user["id"], movie_id),
        fetch="none",
    )
    return WatchlistItemOut(movie_id=movie_id, in_watchlist=False)


@router.get("/users/me/ratings/{movie_id}", response_model=RatingOut)
async def get_user_rating(
    movie_id: int,
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> RatingOut:
    db = _require_db(request)
    _require_movie(request, movie_id)

    row = await db.run_query(
        """
        SELECT rating, updated_at
        FROM user_ratings
        WHERE user_id = %s AND movie_id = %s;
        """,
        (current_user["id"], movie_id),
        fetch="one",
    )
    if not row:
        return RatingOut(movie_id=movie_id, rating=None, updated_at=None)
    return RatingOut(
        movie_id=movie_id,
        rating=int(row["rating"]),
        updated_at=row["updated_at"].isoformat() if row.get("updated_at") else None,
    )


@router.put("/users/me/ratings/{movie_id}", response_model=RatingOut)
async def upsert_user_rating(
    movie_id: int,
    payload: RatingRequest,
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> RatingOut:
    db = _require_db(request)
    _require_movie(request, movie_id)

    # Persist rating immediately without triggering live model retraining.
    row = await db.run_query(
        """
        INSERT INTO user_ratings (user_id, movie_id, rating, updated_at)
        VALUES (%s, %s, %s, NOW())
        ON CONFLICT (user_id, movie_id) DO UPDATE SET
            rating = EXCLUDED.rating,
            updated_at = NOW()
        RETURNING rating, updated_at;
        """,
        (current_user["id"], movie_id, payload.rating),
        fetch="one",
    )
    return RatingOut(
        movie_id=movie_id,
        rating=int(row["rating"]),
        updated_at=row["updated_at"].isoformat() if row.get("updated_at") else None,
    )


@router.delete("/users/me/ratings/{movie_id}", response_model=RatingOut)
async def delete_user_rating(
    movie_id: int,
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> RatingOut:
    db = _require_db(request)
    _require_movie(request, movie_id)

    await db.run_query(
        "DELETE FROM user_ratings WHERE user_id = %s AND movie_id = %s;",
        (current_user["id"], movie_id),
        fetch="none",
    )
    return RatingOut(movie_id=movie_id, rating=None, updated_at=None)


@router.get("/users/me/recommendations", response_model=UserRecommendationsResponse)
async def get_personalized_recommendations(
    request: Request,
    limit: int = Query(default=18, ge=1, le=40),
    current_user: dict = Depends(get_current_user),
) -> UserRecommendationsResponse:
    db = _require_db(request)
    recommender = request.app.state.recommender
    metadata = request.app.state.metadata

    rows = await db.run_query(
        "SELECT movie_id, rating FROM user_ratings WHERE user_id = %s;",
        (current_user["id"],),
        fetch="all",
    )
    rated_items = [(int(r["movie_id"]), int(r["rating"])) for r in (rows or [])]

    mode_used, fallback_applied, raw_results = await recommender.recommend_for_user(
        rated_items,
        limit=limit,
    )
    enriched = await metadata.enrich_many(raw_results)

    return UserRecommendationsResponse(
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
            for item in enriched
        ],
    )
