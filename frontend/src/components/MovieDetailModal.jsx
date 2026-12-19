import { useEffect, useId, useRef, useState } from "react";
import { CONFIG } from "../config.js";
import { useModalA11y } from "../hooks/useModalA11y.js";
import {
  ApiError,
  fetchMovieDetail,
  getAuthToken,
  sanitizeSafeUrl,
  submitMovieRating,
  toggleWatchlistItem
} from "../services/api.js";
import { PosterArtwork } from "./MovieCard.jsx";

function formatRuntime(minutes) {
  if (!Number.isFinite(minutes) || minutes <= 0) return null;
  const hrs = Math.floor(minutes / 60);
  const mins = Math.round(minutes % 60);
  if (hrs === 0) return `${mins}m`;
  return mins > 0 ? `${hrs}h ${mins}m` : `${hrs}h`;
}

function formatMatchPercent(score) {
  if (!Number.isFinite(score) || score <= 0) return null;
  const pct = score <= 1 ? Math.round(score * 100) : Math.round(score);
  return `${Math.min(99, Math.max(1, pct))}% match`;
}

export function MovieDetailModal({
  movieSummary,
  triggerRef,
  watchlistIds,
  onClose,
  onRecommendSimilar,
  onWatchlistChange,
  onRequireAuth,
  onSlowStart,
  onError,
  announce
}) {
  const [fetchedDetail, setFetchedDetail] = useState(null);
  const [localOverrides, setLocalOverrides] = useState({});
  const [backdropFailed, setBackdropFailed] = useState(false);

  const dialogRef = useRef(null);
  const closeBtnRef = useRef(null);
  const titleId = useId();
  const overviewId = useId();

  useEffect(() => {
    setFetchedDetail(null);
    setLocalOverrides({});
    setBackdropFailed(false);
  }, [movieSummary?.movie_id]);

  useEffect(() => {
    if (!movieSummary) return undefined;

    const controller = new AbortController();
    fetchMovieDetail(movieSummary.movie_id, {
      signal: controller.signal,
      onSlowStart
    })
      .then((detail) => {
        if (!controller.signal.aborted && detail) {
          setFetchedDetail(detail);
        }
      })
      .catch((error) => {
        if (error instanceof ApiError && error.isAbort) return;
      });

    return () => controller.abort();
  }, [movieSummary, onSlowStart]);

  useModalA11y({
    isOpen: Boolean(movieSummary),
    dialogRef,
    initialFocusRef: closeBtnRef,
    triggerRef,
    onClose
  });

  if (!movieSummary) return null;

  const detailMatch =
    fetchedDetail && fetchedDetail.movie_id === movieSummary.movie_id
      ? fetchedDetail
      : null;
  const movie = {
    ...movieSummary,
    ...(detailMatch || {}),
    ...(localOverrides.movie_id === movieSummary.movie_id ? localOverrides : {})
  };

  const { ENABLE_AUTH, ENABLE_RATINGS, ENABLE_WATCHLIST, MOCK_MODE } =
    CONFIG.FEATURES;
  const showV2Controls = ENABLE_RATINGS || ENABLE_WATCHLIST;

  const safeBackdrop = sanitizeSafeUrl(movie.backdrop_url || movie.poster_url);
  const safeTrailer = sanitizeSafeUrl(movie.trailer_url);
  const runtimeLabel = formatRuntime(movie.runtime_minutes);
  const matchLabel = formatMatchPercent(movie.similarity_score);
  const isSaved = Boolean(movie.in_watchlist || watchlistIds?.has(movie.movie_id));
  const currentRating = movie.user_rating || 0;

  const handleRate = async (stars) => {
    if (ENABLE_AUTH && !MOCK_MODE && !getAuthToken()) {
      onClose();
      onRequireAuth?.();
      return;
    }

    try {
      await submitMovieRating(movie.movie_id, stars, { onSlowStart });
      setLocalOverrides((prev) => ({
        ...prev,
        movie_id: movie.movie_id,
        user_rating: stars
      }));
      announce?.(`Rated ${movie.title} ${stars} out of 5 stars.`);
    } catch (error) {
      onError?.(error?.message || "Could not save rating.");
    }
  };

  const handleToggleWatchlist = async () => {
    if (ENABLE_AUTH && !MOCK_MODE && !getAuthToken()) {
      onClose();
      onRequireAuth?.();
      return;
    }

    const nextSaved = !isSaved;
    try {
      await toggleWatchlistItem(movie.movie_id, nextSaved, { onSlowStart });
      setLocalOverrides((prev) => ({
        ...prev,
        movie_id: movie.movie_id,
        in_watchlist: nextSaved
      }));
      onWatchlistChange?.(movie.movie_id, nextSaved);
      announce?.(
        nextSaved
          ? `Added ${movie.title} to your watchlist.`
          : `Removed ${movie.title} from your watchlist.`
      );
    } catch (error) {
      onError?.(error?.message || "Could not update watchlist.");
    }
  };

  return (
    <div
      className="modal-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="modal-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={overviewId}
        tabIndex={-1}
      >
        <button
          ref={closeBtnRef}
          type="button"
          className="modal-close-btn"
          onClick={onClose}
          aria-label="Close movie details"
        >
          <span aria-hidden="true">&times;</span>
        </button>

        <div className="modal-hero">
          {safeBackdrop && !backdropFailed && (
            <img
              className="modal-backdrop-img"
              src={safeBackdrop}
              alt=""
              onError={() => setBackdropFailed(true)}
            />
          )}
          <div className="modal-hero-scrim" aria-hidden="true" />
        </div>

        <div className="modal-body">
          <div className="modal-poster-wrap">
            <PosterArtwork movie={movie} lazy={false} />
          </div>

          <div className="modal-content">
            <div className="modal-title-row">
              <h2 id={titleId} className="modal-title">
                {movie.title || "Untitled"}
              </h2>
              {movie.tagline && (
                <p className="modal-tagline">{movie.tagline}</p>
              )}
            </div>

            <div className="modal-meta-row">
              {movie.release_year && (
                <span className="modal-meta-chip">{movie.release_year}</span>
              )}
              {runtimeLabel && (
                <span className="modal-meta-chip">{runtimeLabel}</span>
              )}
              {Number.isFinite(movie.vote_average) && movie.vote_average > 0 && (
                <span className="modal-meta-chip">
                  ★ {movie.vote_average.toFixed(1)} / 10
                </span>
              )}
              {matchLabel && (
                <span className="modal-meta-chip">{matchLabel}</span>
              )}
            </div>

            {Array.isArray(movie.genres) && movie.genres.length > 0 && (
              <div className="modal-genres">
                {movie.genres.map((genre) => (
                  <span key={genre} className="genre-pill">
                    {genre}
                  </span>
                ))}
              </div>
            )}

            <p id={overviewId} className="modal-overview">
              {movie.overview && movie.overview.trim()
                ? movie.overview
                : "Plot overview is currently unavailable for this title."}
            </p>

            {showV2Controls && (
              <div className="modal-v2-controls">
                {ENABLE_RATINGS && (
                  <div className="rating-control">
                    <span className="rating-label">Your rating:</span>
                    <div
                      className="star-buttons"
                      role="group"
                      aria-label="Rate this movie from 1 to 5 stars"
                    >
                      {[1, 2, 3, 4, 5].map((star) => (
                        <button
                          key={star}
                          type="button"
                          className={
                            star <= currentRating
                              ? "star-btn is-filled"
                              : "star-btn"
                          }
                          aria-label={`Rate ${star} out of 5 stars`}
                          aria-pressed={star <= currentRating}
                          onClick={() => handleRate(star)}
                        >
                          ★
                        </button>
                      ))}
                    </div>
                    <span className="rating-status">
                      {currentRating ? `${currentRating}/5` : "Not rated"}
                    </span>
                  </div>
                )}

                {ENABLE_WATCHLIST && (
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    aria-pressed={isSaved}
                    onClick={handleToggleWatchlist}
                  >
                    {isSaved ? "In Watchlist" : "Add to Watchlist"}
                  </button>
                )}
              </div>
            )}

            <div className="modal-actions">
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  onClose();
                  onRecommendSimilar(movie);
                }}
              >
                Recommend Similar Movies
              </button>

              {safeTrailer && (
                <a
                  className="btn btn-outline"
                  href={safeTrailer}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Watch Trailer
                </a>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
