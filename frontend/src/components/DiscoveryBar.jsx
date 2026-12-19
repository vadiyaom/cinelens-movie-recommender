import { CONFIG } from "../config.js";

export function GenreChips({ genres, selectedGenre, onSelectGenre }) {
  const chipList = ["", ...genres];

  return (
    <div className="genre-bar-wrap">
      <div
        className="genre-chip-list"
        role="group"
        aria-label="Filter movies by genre"
      >
        {chipList.map((genre) => {
          const isAll = genre === "";
          const isActive = selectedGenre === genre;
          return (
            <button
              key={isAll ? "__all__" : genre}
              type="button"
              className={isActive ? "genre-chip is-active" : "genre-chip"}
              aria-pressed={isActive}
              onClick={() => onSelectGenre(genre)}
            >
              {isAll ? "All" : genre}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function DiscoveryBar({
  viewType,
  selectedGenre,
  seedMovie,
  activeSearchQuery,
  recommendationMode,
  genres,
  onSelectGenre,
  onChangeMode,
  onViewSeedDetails,
  onResetDiscovery
}) {
  const genreSuffix = selectedGenre ? ` in ${selectedGenre}` : "";

  let heading = selectedGenre ? `Popular ${selectedGenre} Movies` : "Popular Picks";
  let subtitle =
    "Select any movie to explore details or generate tailored recommendations.";

  if (viewType === "recommendations" && seedMovie) {
    heading = `Recommended Movies${genreSuffix}`;
    subtitle =
      recommendationMode === "hybrid"
        ? "Hybrid / Vector ranking tailored from your selected movie."
        : "Content similarity tailored from your selected movie.";
  } else if (viewType === "search") {
    heading = `Search Results${genreSuffix}`;
    subtitle = `Showing matches for "${activeSearchQuery}".`;
  } else if (viewType === "watchlist") {
    heading = `Your Watchlist${genreSuffix}`;
    subtitle = "Movies you saved for later viewing.";
  }

  return (
    <section className="controls-section" aria-label="Discovery and filters">
      <div className="container">
        <div className="controls-top-row">
          <div className="heading-block">
            <h1 id="view-heading" className="view-heading">
              {heading}
            </h1>
            <p className="view-subtitle">{subtitle}</p>
          </div>

          {CONFIG.FEATURES.ENABLE_VECTOR_MODE && (
            <div
              className="mode-switcher"
              role="group"
              aria-label="Recommendation engine mode"
            >
              <button
                type="button"
                className={
                  recommendationMode === "content"
                    ? "mode-btn is-active"
                    : "mode-btn"
                }
                aria-pressed={recommendationMode === "content"}
                onClick={() => onChangeMode("content")}
              >
                Content-Based
              </button>
              <button
                type="button"
                className={
                  recommendationMode === "hybrid"
                    ? "mode-btn is-active"
                    : "mode-btn"
                }
                aria-pressed={recommendationMode === "hybrid"}
                onClick={() => onChangeMode("hybrid")}
              >
                Hybrid / Vector
              </button>
            </div>
          )}
        </div>

        {viewType === "recommendations" && seedMovie && (
          <div className="seed-banner">
            <div className="seed-banner-info">
              <span className="seed-label">Based on:</span>
              <strong className="seed-title">{seedMovie.title}</strong>
              <span className="seed-meta">
                {[
                  seedMovie.release_year,
                  Array.isArray(seedMovie.genres) && seedMovie.genres.length > 0
                    ? seedMovie.genres.slice(0, 3).join(" · ")
                    : null
                ]
                  .filter(Boolean)
                  .join(" — ")}
              </span>
            </div>
            <div className="seed-banner-actions">
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={(e) => onViewSeedDetails(seedMovie, e.currentTarget)}
              >
                View Details
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={onResetDiscovery}
              >
                Reset
              </button>
            </div>
          </div>
        )}

        <GenreChips
          genres={genres}
          selectedGenre={selectedGenre}
          onSelectGenre={onSelectGenre}
        />
      </div>
    </section>
  );
}
