/**
 * Public frontend configuration and v1/v2 feature flags.
 * Note: All VITE_* values are bundled into client code. Never store TMDB
 * credentials or Neon/PostgreSQL URLs in .env or frontend config.
 */
const envBaseUrl =
  typeof import.meta !== "undefined" && import.meta.env?.VITE_API_BASE_URL
    ? String(import.meta.env.VITE_API_BASE_URL).trim()
    : "";

export const CONFIG = Object.freeze({
  API_BASE_URL: (envBaseUrl || "http://127.0.0.1:8000").replace(/\/+$/, ""),

  // Timings tuned for debounced search and Render/Neon free-tier cold wakes.
  SEARCH_DEBOUNCE_MS: 300,
  WAKE_NOTICE_DELAY_MS: 4000,
  SEARCH_TIMEOUT_MS: 15000,
  REQUEST_TIMEOUT_MS: 65000,

  // Query bounds aligned with FastAPI endpoints.
  SEARCH_LIMIT: 8,
  GRID_LIMIT: 24,
  RECOMMENDATION_LIMIT: 18,

  DEFAULT_GENRES: [
    "Action",
    "Adventure",
    "Animation",
    "Comedy",
    "Crime",
    "Documentary",
    "Drama",
    "Fantasy",
    "Horror",
    "Mystery",
    "Romance",
    "Sci-Fi",
    "Thriller"
  ],

  // Feature flags: MOCK_MODE=false connects directly to the FastAPI backend.
  FEATURES: {
    MOCK_MODE: false,
    ENABLE_AUTH: false,
    ENABLE_RATINGS: false,
    ENABLE_WATCHLIST: false,
    ENABLE_VECTOR_MODE: false
  }
});
