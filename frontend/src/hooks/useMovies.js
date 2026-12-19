import { useCallback, useEffect, useRef, useState } from "react";
import { CONFIG } from "../config.js";
import {
  ApiError,
  fetchGenres,
  fetchPopularMovies,
  fetchRecommendations,
  fetchWatchlist,
  getAuthToken,
  searchMovies
} from "../services/api.js";

/**
 * Coordinates movie discovery, recommendations, genre filtering, watchlist view,
 * request cancellation via AbortController, and non-destructive error recovery.
 */
export function useMovies({ onSlowStart, announce }) {
  const [viewType, setViewType] = useState("popular"); // "popular" | "recommendations" | "search" | "watchlist"
  const [selectedGenre, setSelectedGenre] = useState("");
  const [seedMovie, setSeedMovie] = useState(null);
  const [activeSearchQuery, setActiveSearchQuery] = useState("");
  const [recommendationMode, setRecommendationMode] = useState("content");
  const [movies, setMovies] = useState([]);
  const [genres, setGenres] = useState(CONFIG.DEFAULT_GENRES);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [canRetry, setCanRetry] = useState(false);
  const [watchlistIds, setWatchlistIds] = useState(() => new Set());

  const gridAbortRef = useRef(null);
  const retryActionRef = useRef(null);
  const mountedRef = useRef(true);

  const startFreshController = useCallback(() => {
    if (gridAbortRef.current) {
      gridAbortRef.current.abort();
    }
    const controller = new AbortController();
    gridAbortRef.current = controller;
    return controller.signal;
  }, []);

  const clearError = useCallback(() => {
    setErrorMessage("");
    setCanRetry(false);
    retryActionRef.current = null;
  }, []);

  const runGridFetch = useCallback(
    async (loaderFn, retryFn) => {
      const signal = startFreshController();
      setIsLoading(true);
      clearError();

      try {
        await loaderFn(signal);
      } catch (error) {
        if (error instanceof ApiError && error.isAbort) return;
        if (!mountedRef.current) return;

        const message =
          error?.message || "Unable to load movies. Please try again.";
        retryActionRef.current = retryFn;
        setErrorMessage(message);
        setCanRetry(typeof retryFn === "function");
        announce?.(message);
      } finally {
        if (mountedRef.current && !signal.aborted) {
          setIsLoading(false);
        }
      }
    },
    [announce, clearError, startFreshController]
  );

  const loadPopular = useCallback(
    (genre = selectedGenre) => {
      setViewType("popular");
      setSeedMovie(null);
      setActiveSearchQuery("");

      const retryFn = () => loadPopular(genre);
      return runGridFetch(async (signal) => {
        const data = await fetchPopularMovies({
          genre,
          limit: CONFIG.GRID_LIMIT,
          signal,
          onSlowStart
        });
        const items = data?.items || [];
        setMovies(items);
        announce?.(`Loaded ${items.length} popular movies.`);
      }, retryFn);
    },
    [announce, onSlowStart, runGridFetch, selectedGenre]
  );

  const loadRecommendations = useCallback(
    (seed, genre = selectedGenre, mode = recommendationMode) => {
      if (!seed) return Promise.resolve();
      setViewType("recommendations");
      setSeedMovie(seed);

      const retryFn = () => loadRecommendations(seed, genre, mode);
      return runGridFetch(async (signal) => {
        const data = await fetchRecommendations(seed.movie_id, {
          mode,
          genre,
          limit: CONFIG.RECOMMENDATION_LIMIT,
          signal,
          onSlowStart
        });
        if (data?.seed_movie) {
          setSeedMovie(data.seed_movie);
        }
        const items = data?.items || [];
        setMovies(items);
        announce?.(`Loaded ${items.length} recommendations based on ${seed.title}.`);
      }, retryFn);
    },
    [announce, onSlowStart, recommendationMode, runGridFetch, selectedGenre]
  );

  const loadSearchResults = useCallback(
    (query, genre = selectedGenre) => {
      const trimmed = (query || "").trim();
      if (!trimmed) {
        return loadPopular(genre);
      }

      setViewType("search");
      setSeedMovie(null);
      setActiveSearchQuery(trimmed);

      const retryFn = () => loadSearchResults(trimmed, genre);
      return runGridFetch(async (signal) => {
        const data = await searchMovies({
          query: trimmed,
          genre,
          limit: CONFIG.GRID_LIMIT,
          signal,
          onSlowStart
        });
        const items = data?.items || [];
        setMovies(items);
        announce?.(`Found ${items.length} movies matching ${trimmed}.`);
      }, retryFn);
    },
    [announce, loadPopular, onSlowStart, runGridFetch, selectedGenre]
  );

  const loadWatchlist = useCallback(
    (genre = selectedGenre) => {
      if (!CONFIG.FEATURES.ENABLE_WATCHLIST) return Promise.resolve();
      if (CONFIG.FEATURES.ENABLE_AUTH && !CONFIG.FEATURES.MOCK_MODE && !getAuthToken()) {
        return Promise.resolve();
      }

      setViewType("watchlist");
      setSeedMovie(null);
      setActiveSearchQuery("");

      const retryFn = () => loadWatchlist(genre);
      return runGridFetch(async (signal) => {
        const data = await fetchWatchlist({ signal, onSlowStart });
        const allItems = data?.items || [];
        setWatchlistIds(new Set(allItems.map((m) => m.movie_id)));
        const filtered = genre
          ? allItems.filter((m) => Array.isArray(m.genres) && m.genres.includes(genre))
          : allItems;
        setMovies(filtered);
        announce?.(`Loaded ${filtered.length} watchlist movies.`);
      }, retryFn);
    },
    [announce, onSlowStart, runGridFetch, selectedGenre]
  );

  const selectGenre = useCallback(
    (nextGenre) => {
      if (nextGenre === selectedGenre) return;
      setSelectedGenre(nextGenre);
      announce?.(nextGenre ? `Filtering by ${nextGenre}` : "Showing all genres");

      if (viewType === "recommendations" && seedMovie) {
        loadRecommendations(seedMovie, nextGenre, recommendationMode);
      } else if (viewType === "search" && activeSearchQuery) {
        loadSearchResults(activeSearchQuery, nextGenre);
      } else if (viewType === "watchlist") {
        loadWatchlist(nextGenre);
      } else {
        loadPopular(nextGenre);
      }
    },
    [
      activeSearchQuery,
      announce,
      loadPopular,
      loadRecommendations,
      loadSearchResults,
      loadWatchlist,
      recommendationMode,
      seedMovie,
      selectedGenre,
      viewType
    ]
  );

  const changeRecommendationMode = useCallback(
    (nextMode) => {
      if (!nextMode || nextMode === recommendationMode) return;
      setRecommendationMode(nextMode);
      if (viewType === "recommendations" && seedMovie) {
        loadRecommendations(seedMovie, selectedGenre, nextMode);
      }
    },
    [loadRecommendations, recommendationMode, seedMovie, selectedGenre, viewType]
  );

  const resetDiscovery = useCallback(() => {
    setSelectedGenre("");
    setSeedMovie(null);
    setActiveSearchQuery("");
    return loadPopular("");
  }, [loadPopular]);

  const retryLastAction = useCallback(() => {
    if (typeof retryActionRef.current === "function") {
      retryActionRef.current();
    }
  }, []);

  const syncWatchlistMembership = useCallback((movieId, saved) => {
    setWatchlistIds((prev) => {
      const next = new Set(prev);
      if (saved) {
        next.add(Number(movieId));
      } else {
        next.delete(Number(movieId));
      }
      return next;
    });
  }, []);

  // Initial cold-start mount: load popular movies & genres cleanly.
  useEffect(() => {
    mountedRef.current = true;
    const genreController = new AbortController();

    loadPopular("");

    fetchGenres({ signal: genreController.signal, onSlowStart })
      .then((data) => {
        if (mountedRef.current && Array.isArray(data?.genres) && data.genres.length > 0) {
          setGenres(data.genres);
        }
      })
      .catch(() => {
        // Keep DEFAULT_GENRES fallback silently.
      });

    return () => {
      mountedRef.current = false;
      genreController.abort();
      if (gridAbortRef.current) {
        gridAbortRef.current.abort();
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return {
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
  };
}
