from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.db import NeonDatabase
from app.routers import movies, users
from app.schemas import ErrorDetail, ErrorResponse, FeatureStatus, HealthResponse
from app.services.metadata import MetadataService
from app.services.recommender import RecommenderService
from app.services.search import SearchService

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level, logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
# Prevent httpx/httpcore from logging query strings containing API keys.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

STATUS_CODE_TO_ERROR_CODE = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = NeonDatabase(settings)
    recommender = RecommenderService(settings, db)
    recommender.load_artifacts()
    metadata = MetadataService(settings, db)
    search = SearchService(db, recommender)

    await metadata.startup()
    await db.startup()

    app.state.settings = settings
    app.state.db = db
    app.state.recommender = recommender
    app.state.metadata = metadata
    app.state.search = search

    try:
        yield
    finally:
        await db.shutdown()
        await metadata.shutdown()


app = FastAPI(
    title="CineLens Recommendation API",
    version=settings.app_version,
    description=(
        "Movie recommendation backend powered by MovieLens offline artifacts, "
        "OMDb (+ optional Fanart.tv) metadata caching, and optional Neon PostgreSQL (pg_trgm + pgvector)."
    ),
    lifespan=lifespan,
)

# Explicit CORS policy: never combine wildcard "*" with allow_credentials=True.
has_wildcard_origin = "*" in settings.allowed_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=not has_wildcard_origin,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = STATUS_CODE_TO_ERROR_CODE.get(exc.status_code, "HTTP_ERROR")
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    body = ErrorResponse(error=ErrorDetail(code=code, message=message))
    return JSONResponse(status_code=exc.status_code, content=body.model_dump())


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    first_err = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(part) for part in first_err.get("loc", []))
    msg = first_err.get("msg", "Invalid request parameters.")
    detail_msg = f"{loc}: {msg}" if loc else msg
    body = ErrorResponse(error=ErrorDetail(code="VALIDATION_ERROR", message=detail_msg))
    return JSONResponse(
        status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
        content=body.model_dump(),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled exception in API handler (%s).", type(exc).__name__)
    body = ErrorResponse(
        error=ErrorDetail(
            code="INTERNAL_ERROR",
            message="An internal server error occurred.",
        )
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=body.model_dump(),
    )


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check(
    request: Request,
    check_db: bool = Query(
        default=False,
        description="Set true only for deep smoke checks; false avoids waking idle Neon DB.",
    ),
) -> HealthResponse:
    recommender: RecommenderService = request.app.state.recommender
    db: NeonDatabase = request.app.state.db

    if not settings.enable_db:
        db_status = "disabled"
    elif not check_db:
        db_status = "skipped"
    elif db.is_connected:
        ok = await db.refresh_extension_flags()
        db_status = "ok" if ok else "unavailable"
    else:
        db_status = "unavailable"

    overall_status = "ok" if recommender.artifacts_loaded else "degraded"
    return HealthResponse(
        status=overall_status,  # type: ignore[arg-type]
        version=settings.app_version,
        artifacts_loaded=recommender.artifacts_loaded,
        artifact_version=recommender.artifact_version,
        movie_count=len(recommender.records),
        db_status=db_status,  # type: ignore[arg-type]
        features=FeatureStatus(
            db_enabled=settings.enable_db,
            pg_trgm=db.pg_trgm_ready,
            pgvector=db.pgvector_ready,
            auth=settings.enable_auth,
        ),
    )


app.include_router(movies.router)

if settings.enable_auth:
    app.include_router(users.router)
