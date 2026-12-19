import { useEffect, useState } from "react";
import { sanitizeSafeUrl } from "../services/api.js";

function formatMatchPercent(score) {
  if (!Number.isFinite(score) || score <= 0) return null;
  const pct = score <= 1 ? Math.round(score * 100) : Math.round(score);
  return `${Math.min(99, Math.max(1, pct))}% match`;
}

export function PosterArtwork({ movie, lazy = true }) {
  const [imgFailed, setImgFailed] = useState(false);
  const safePoster = sanitizeSafeUrl(movie.poster_url);

  useEffect(() => {
    setImgFailed(false);
  }, [movie.movie_id, safePoster]);

  if (!safePoster || imgFailed) {
    return (
      <div className="poster-fallback">
        <span className="poster-fallback-icon" aria-hidden="true">
          <svg
            viewBox="0 0 24 24"
            width="36"
            height="36"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <rect x="2" y="4" width="20" height="16" rx="2" />
            <path d="M7 4v16M17 4v16M2 9h5M2 15h5M17 9h5M17 15h5" />
          </svg>
        </span>
        <span className="poster-fallback-label">Poster unavailable</span>
      </div>
    );
  }

  return (
    <img
      className="poster-img"
      src={safePoster}
      alt={`${movie.title} poster`}
      loading={lazy ? "lazy" : undefined}
      decoding="async"
      onError={() => setImgFailed(true)}
    />
  );
}

export function MovieCard({ movie, onOpenDetail, onFindSimilar }) {
  const matchLabel = formatMatchPercent(movie.similarity_score);

  return (
    <article className="movie-card">
      <button
        type="button"
        className="movie-card-trigger"
        aria-label={`Open details for ${movie.title}${
          movie.release_year ? ` (${movie.release_year})` : ""
        }`}
        onClick={(e) => onOpenDetail(movie, e.currentTarget)}
      >
        <div className="poster-frame">
          <PosterArtwork movie={movie} lazy />
          {matchLabel && <span className="match-badge">{matchLabel}</span>}
          {Number.isFinite(movie.vote_average) && movie.vote_average > 0 && (
            <span className="rating-badge">
              ★ {movie.vote_average.toFixed(1)}
            </span>
          )}
        </div>

        <div className="card-body">
          <h2 className="card-title">{movie.title}</h2>
          <div className="card-meta">
            {movie.release_year && (
              <span className="card-year">{movie.release_year}</span>
            )}
            {Array.isArray(movie.genres) && movie.genres.length > 0 && (
              <span className="card-genres">
                {movie.genres.slice(0, 2).join(" · ")}
              </span>
            )}
          </div>
        </div>
      </button>

      <div className="card-footer">
        <button
          type="button"
          className="card-similar-btn"
          aria-label={`Find movies similar to ${movie.title}`}
          onClick={() => onFindSimilar(movie)}
        >
          Find Similar
        </button>
      </div>
    </article>
  );
}
