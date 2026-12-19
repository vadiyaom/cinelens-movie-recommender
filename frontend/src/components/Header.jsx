import { CONFIG } from "../config.js";
import { SearchBar } from "./SearchBar.jsx";

export function Header({
  searchQuery,
  onSearchQueryChange,
  selectedGenre,
  onResetHome,
  onSelectSuggestion,
  onSubmitSearch,
  onClearSearch,
  onSlowStart,
  onSearchError,
  announce,
  user,
  watchlistCount,
  isWatchlistView,
  onToggleWatchlistView,
  onOpenAuthModal,
  onLogout
}) {
  const { ENABLE_AUTH, ENABLE_WATCHLIST } = CONFIG.FEATURES;
  const showAccountSlot = ENABLE_AUTH || ENABLE_WATCHLIST;

  return (
    <header className="site-header">
      <div className="container header-inner">
        <button
          type="button"
          className="brand-button"
          onClick={onResetHome}
          aria-label="CineLens home — reset to popular movies"
        >
          <span className="brand-mark" aria-hidden="true">
            <img
              src="/logo.svg"
              alt=""
              width="40"
              height="40"
              className="brand-logo-img"
            />
          </span>
          <span className="brand-text">
            <span className="brand-name">
              Cine<span className="brand-name-accent">Lens</span>
            </span>
            <span className="brand-tag">Movie Discovery</span>
          </span>
        </button>

        <SearchBar
          query={searchQuery}
          onQueryChange={onSearchQueryChange}
          selectedGenre={selectedGenre}
          onSelectSuggestion={onSelectSuggestion}
          onSubmitSearch={onSubmitSearch}
          onClearSearch={onClearSearch}
          onSlowStart={onSlowStart}
          onError={onSearchError}
          announce={announce}
        />

        {showAccountSlot && (
          <div className="header-account-slot">
            {ENABLE_WATCHLIST && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                aria-pressed={isWatchlistView}
                onClick={onToggleWatchlistView}
              >
                Watchlist <span className="count-pill">{watchlistCount}</span>
              </button>
            )}

            {ENABLE_AUTH && !user && (
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={(e) => onOpenAuthModal(e.currentTarget)}
              >
                Sign In
              </button>
            )}

            {ENABLE_AUTH && user && (
              <div className="user-pill">
                <span className="user-pill-name">
                  {user.username || user.email}
                </span>
                <button
                  type="button"
                  className="btn btn-ghost btn-xs"
                  onClick={onLogout}
                >
                  Sign Out
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </header>
  );
}
