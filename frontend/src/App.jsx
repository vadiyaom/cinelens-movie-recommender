import { useCallback, useRef, useState } from "react";
import { CONFIG } from "./config.js";
import { useMovies } from "./hooks/useMovies.js";
import { useWakeTimer } from "./hooks/useWakeTimer.js";
import { clearAuthSession, getAuthToken, getStoredUser } from "./services/api.js";
import { Header } from "./components/Header.jsx";
import { DiscoveryBar } from "./components/DiscoveryBar.jsx";
import { ErrorAlert, WakeBanner } from "./components/StatusBanners.jsx";
import { MovieGrid } from "./components/MovieGrid.jsx";
import { MovieDetailModal } from "./components/MovieDetailModal.jsx";
import { AuthModal } from "./components/AuthModal.jsx";
import { Footer } from "./components/Footer.jsx";

export default function App() {
  const [searchInput, setSearchInput] = useState("");
  const [liveMessage, setLiveMessage] = useState("");
  const [modalMovie, setModalMovie] = useState(null);
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [user, setUser] = useState(() => getStoredUser());
  const [inlineError, setInlineError] = useState("");

  const modalTriggerRef = useRef(null);
  const { isWaking, onSlowStart } = useWakeTimer();

  const announce = useCallback((message) => {
    setLiveMessage("");
    window.requestAnimationFrame(() => {
      setLiveMessage(message);
    });
  }, []);

  const {
    viewType,
    selectedGenre,
    seedMovie,
    activeSearchQuery,
    recommendationMode,
    movies,
    genres,
    isLoading,
    errorMessage,
    canRetry,
    watchlistIds,
    clearError,
    retryLastAction,
    loadPopular,
    loadRecommendations,
    loadSearchResults,
    loadWatchlist,
    selectGenre,
    changeRecommendationMode,
    resetDiscovery,
    syncWatchlistMembership
  } = useMovies({ onSlowStart, announce });

  const combinedError = errorMessage || inlineError;

  const handleCloseDetail = useCallback(() => setModalMovie(null), []);
  const handleCloseAuth = useCallback(() => setIsAuthModalOpen(false), []);

  const handleOpenDetail = useCallback((movie, triggerEl) => {
    modalTriggerRef.current = triggerEl || document.activeElement;
    setModalMovie(movie);
  }, []);

  const handleFindSimilar = useCallback(
    (movie) => {
      setInlineError("");
      loadRecommendations(movie);
      document
        .getElementById("view-heading")
        ?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    },
    [loadRecommendations]
  );

  const handleResetHome = useCallback(() => {
    setSearchInput("");
    setInlineError("");
    resetDiscovery();
  }, [resetDiscovery]);

  const handleClearSearch = useCallback(() => {
    setSearchInput("");
    setInlineError("");
    if (viewType === "search") {
      loadPopular();
    }
  }, [loadPopular, viewType]);

  const handleToggleWatchlistView = useCallback(() => {
    if (
      CONFIG.FEATURES.ENABLE_AUTH &&
      !CONFIG.FEATURES.MOCK_MODE &&
      !getAuthToken()
    ) {
      setIsAuthModalOpen(true);
      return;
    }

    if (viewType === "watchlist") {
      loadPopular();
    } else {
      loadWatchlist();
    }
  }, [loadPopular, loadWatchlist, viewType]);

  const handleLogout = useCallback(() => {
    clearAuthSession();
    setUser(null);
    if (viewType === "watchlist") {
      loadPopular();
    }
    announce("Signed out.");
  }, [announce, loadPopular, viewType]);

  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to movies
      </a>

      <div className="sr-only" aria-live="polite" aria-atomic="true">
        {liveMessage}
      </div>

      <Header
        searchQuery={searchInput}
        onSearchQueryChange={(val) => {
          setSearchInput(val);
          if (!val.trim() && viewType === "search") {
            loadPopular();
          }
        }}
        selectedGenre={selectedGenre}
        onResetHome={handleResetHome}
        onSelectSuggestion={(movie) => {
          setInlineError("");
          loadRecommendations(movie);
        }}
        onSubmitSearch={(query) => {
          setInlineError("");
          loadSearchResults(query);
        }}
        onClearSearch={handleClearSearch}
        onSlowStart={onSlowStart}
        onSearchError={setInlineError}
        announce={announce}
        user={user}
        watchlistCount={watchlistIds.size}
        isWatchlistView={viewType === "watchlist"}
        onToggleWatchlistView={handleToggleWatchlistView}
        onOpenAuthModal={(triggerEl) => {
          modalTriggerRef.current = triggerEl || document.activeElement;
          setIsAuthModalOpen(true);
        }}
        onLogout={handleLogout}
      />

      <main id="main-content" className="main-content">
        <DiscoveryBar
          viewType={viewType}
          selectedGenre={selectedGenre}
          seedMovie={seedMovie}
          activeSearchQuery={activeSearchQuery}
          recommendationMode={recommendationMode}
          genres={genres}
          onSelectGenre={selectGenre}
          onChangeMode={changeRecommendationMode}
          onViewSeedDetails={handleOpenDetail}
          onResetDiscovery={handleResetHome}
        />

        <section className="status-section" aria-label="Service status">
          <div className="container">
            <WakeBanner visible={isWaking} />
            <ErrorAlert
              message={combinedError}
              canRetry={Boolean(errorMessage && canRetry)}
              onRetry={() => {
                setInlineError("");
                retryLastAction();
              }}
              onDismiss={() => {
                setInlineError("");
                clearError();
              }}
            />
          </div>
        </section>

        <section className="catalog-section" aria-labelledby="view-heading">
          <div className="container">
            <MovieGrid
              movies={movies}
              isLoading={isLoading}
              errorMessage={combinedError}
              viewType={viewType}
              searchQuery={activeSearchQuery}
              onOpenDetail={handleOpenDetail}
              onFindSimilar={handleFindSimilar}
              onReset={handleResetHome}
            />
          </div>
        </section>
      </main>

      <Footer />

      <MovieDetailModal
        movieSummary={modalMovie}
        triggerRef={modalTriggerRef}
        watchlistIds={watchlistIds}
        onClose={handleCloseDetail}
        onRecommendSimilar={handleFindSimilar}
        onWatchlistChange={(movieId, saved) => {
          syncWatchlistMembership(movieId, saved);
          if (viewType === "watchlist") {
            loadWatchlist();
          }
        }}
        onRequireAuth={() => setIsAuthModalOpen(true)}
        onSlowStart={onSlowStart}
        onError={setInlineError}
        announce={announce}
      />

      {CONFIG.FEATURES.ENABLE_AUTH && (
        <AuthModal
          isOpen={isAuthModalOpen}
          triggerRef={modalTriggerRef}
          onClose={handleCloseAuth}
          onAuthSuccess={(signedInUser) => {
            setUser(signedInUser);
            announce(`Signed in as ${signedInUser.username || signedInUser.email}.`);
          }}
          onSlowStart={onSlowStart}
        />
      )}
    </>
  );
}
