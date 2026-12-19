import { useEffect, useId, useRef, useState } from "react";
import { CONFIG } from "../config.js";
import { useDebounce } from "../hooks/useDebounce.js";
import { ApiError, sanitizeSafeUrl, searchMovies } from "../services/api.js";

/**
 * Controlled fuzzy search input with 300ms debounce, AbortController request
 * cancellation, keyboard navigation, and accessible combobox/listbox semantics.
 */
export function SearchBar({
  query,
  onQueryChange,
  selectedGenre,
  onSelectSuggestion,
  onSubmitSearch,
  onClearSearch,
  onSlowStart,
  onError,
  announce
}) {
  const [suggestions, setSuggestions] = useState([]);
  const [isOpen, setIsOpen] = useState(false);
  const [isSearching, setIsSearching] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState(-1);
  const [hasSearchedOnce, setHasSearchedOnce] = useState(false);

  const debouncedQuery = useDebounce(query, CONFIG.SEARCH_DEBOUNCE_MS);
  const shellRef = useRef(null);
  const inputRef = useRef(null);
  const optionRefs = useRef([]);
  const abortRef = useRef(null);
  const selectedTitleRef = useRef(null);

  const callbacksRef = useRef({ onSlowStart, onError, announce });
  callbacksRef.current = { onSlowStart, onError, announce };

  const listboxId = useId();
  const inputId = useId();

  useEffect(() => {
    const handleOutsideClick = (event) => {
      if (shellRef.current && !shellRef.current.contains(event.target)) {
        setIsOpen(false);
        setHighlightedIndex(-1);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  useEffect(() => {
    const trimmed = debouncedQuery.trim();
    if (!trimmed) {
      if (abortRef.current) abortRef.current.abort();
      setSuggestions([]);
      setIsOpen(false);
      setIsSearching(false);
      setHighlightedIndex(-1);
      setHasSearchedOnce(false);
      return;
    }

    if (selectedTitleRef.current && trimmed === selectedTitleRef.current.trim()) {
      return;
    }

    if (abortRef.current) {
      abortRef.current.abort();
    }
    const controller = new AbortController();
    abortRef.current = controller;
    setIsSearching(true);

    searchMovies({
      query: trimmed,
      genre: selectedGenre,
      limit: CONFIG.SEARCH_LIMIT,
      signal: controller.signal,
      onSlowStart: callbacksRef.current.onSlowStart
    })
      .then((data) => {
        if (controller.signal.aborted) return;
        const items = data?.items || [];
        setSuggestions(items);
        setHasSearchedOnce(true);
        setIsOpen(true);
        setHighlightedIndex(-1);
        callbacksRef.current.announce?.(`${items.length} movie suggestions available`);
      })
      .catch((error) => {
        if (error instanceof ApiError && error.isAbort) return;
        setSuggestions([]);
        setIsOpen(false);
        callbacksRef.current.onError?.(error?.message || "Search lookup failed.");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsSearching(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [debouncedQuery, selectedGenre]);

  useEffect(() => {
    if (highlightedIndex >= 0 && optionRefs.current[highlightedIndex]) {
      optionRefs.current[highlightedIndex].scrollIntoView({ block: "nearest" });
    }
  }, [highlightedIndex]);

  const handleSelectItem = (movie) => {
    selectedTitleRef.current = movie.title;
    onQueryChange(movie.title);
    setIsOpen(false);
    setHighlightedIndex(-1);
    onSelectSuggestion(movie);
  };

  const handleKeyDown = (event) => {
    if (event.key === "ArrowDown") {
      if (suggestions.length === 0) return;
      event.preventDefault();
      setIsOpen(true);
      setHighlightedIndex((prev) =>
        prev < suggestions.length - 1 ? prev + 1 : 0
      );
    } else if (event.key === "ArrowUp") {
      if (suggestions.length === 0) return;
      event.preventDefault();
      setIsOpen(true);
      setHighlightedIndex((prev) =>
        prev > 0 ? prev - 1 : suggestions.length - 1
      );
    } else if (event.key === "Escape") {
      if (isOpen) {
        event.preventDefault();
        setIsOpen(false);
        setHighlightedIndex(-1);
      }
    } else if (event.key === "Enter") {
      if (isOpen && highlightedIndex >= 0 && suggestions[highlightedIndex]) {
        event.preventDefault();
        handleSelectItem(suggestions[highlightedIndex]);
      }
    }
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    if (abortRef.current) abortRef.current.abort();
    setIsOpen(false);
    setHighlightedIndex(-1);
    onSubmitSearch(query);
  };

  const handleClear = () => {
    if (abortRef.current) abortRef.current.abort();
    setSuggestions([]);
    setIsOpen(false);
    setHighlightedIndex(-1);
    setHasSearchedOnce(false);
    onClearSearch();
    inputRef.current?.focus();
  };

  const activeDescendantId =
    isOpen && highlightedIndex >= 0 && suggestions[highlightedIndex]
      ? `${listboxId}-opt-${suggestions[highlightedIndex].movie_id}`
      : undefined;

  return (
    <div className="search-shell" ref={shellRef}>
      <form className="search-form" role="search" onSubmit={handleSubmit} noValidate>
        <label htmlFor={inputId} className="sr-only">
          Search movies by title
        </label>
        <span className="search-icon" aria-hidden="true">
          <svg
            viewBox="0 0 24 24"
            width="18"
            height="18"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
        </span>
        <input
          ref={inputRef}
          id={inputId}
          className="search-input"
          type="search"
          name="q"
          value={query}
          onChange={(e) => {
            selectedTitleRef.current = null;
            onQueryChange(e.target.value);
          }}
          onFocus={() => {
            if (query.trim() && (suggestions.length > 0 || hasSearchedOnce)) {
              setIsOpen(true);
            }
          }}
          onKeyDown={handleKeyDown}
          autoComplete="off"
          spellCheck={false}
          placeholder="Search movies (typo-tolerant, e.g. Incepion)…"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={isOpen}
          aria-controls={listboxId}
          aria-activedescendant={activeDescendantId}
        />
        {isSearching && (
          <span
            className="search-spinner"
            role="status"
            aria-label="Searching movies"
          />
        )}
        {query.length > 0 && (
          <button
            type="button"
            className="search-clear-btn"
            onClick={handleClear}
            aria-label="Clear search"
          >
            <span aria-hidden="true">&times;</span>
          </button>
        )}
      </form>

      {isOpen && (
        <ul
          id={listboxId}
          className="search-suggestions"
          role="listbox"
          aria-label="Movie title suggestions"
        >
          {suggestions.length === 0 ? (
            <li className="suggestion-empty">
              No quick matches for &ldquo;{query.trim()}&rdquo;. Press Enter to run full search.
            </li>
          ) : (
            suggestions.map((movie, index) => {
              const safeThumb = sanitizeSafeUrl(movie.poster_url);
              const isHighlighted = index === highlightedIndex;
              const optionId = `${listboxId}-opt-${movie.movie_id}`;

              return (
                <li
                  key={movie.movie_id}
                  id={optionId}
                  ref={(el) => {
                    optionRefs.current[index] = el;
                  }}
                  role="option"
                  aria-selected={isHighlighted}
                  className={
                    isHighlighted
                      ? "suggestion-item is-highlighted"
                      : "suggestion-item"
                  }
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => handleSelectItem(movie)}
                >
                  <div className="suggestion-thumb">
                    {safeThumb ? (
                      <img src={safeThumb} alt="" loading="lazy" />
                    ) : (
                      <div className="suggestion-thumb-fallback">
                        {(movie.title || "?").slice(0, 2).toUpperCase()}
                      </div>
                    )}
                  </div>
                  <div className="suggestion-body">
                    <div className="suggestion-title">{movie.title}</div>
                    <div className="suggestion-meta">
                      {[
                        movie.release_year,
                        Array.isArray(movie.genres) && movie.genres.length > 0
                          ? movie.genres.slice(0, 2).join(" · ")
                          : null
                      ]
                        .filter(Boolean)
                        .join(" — ")}
                    </div>
                  </div>
                  <span className="suggestion-action-hint">Recommend</span>
                </li>
              );
            })
          )}
        </ul>
      )}
    </div>
  );
}
