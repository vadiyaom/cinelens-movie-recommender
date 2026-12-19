import { CONFIG } from "../config.js";
import {
  MOCK_MOVIES,
  computeMockSimilarity,
  computeTrigramScore,
  toMockSummary
} from "./mockData.js";

const AUTH_TOKEN_KEY = "cinelens_auth_token";
const AUTH_USER_KEY = "cinelens_auth_user";

if (CONFIG.FEATURES.MOCK_MODE) {
  console.warn(
    "[CineLens] MOCK_MODE is enabled in src/config.js — serving local mock data instead of the live FastAPI backend."
  );
}

export class ApiError extends Error {
  constructor(
    message,
    {
      status = 0,
      code = "API_ERROR",
      retryAfterSeconds = null,
      isTimeout = false,
      isAbort = false,
      isNetwork = false
    } = {}
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryAfterSeconds = retryAfterSeconds;
    this.isTimeout = isTimeout;
    this.isAbort = isAbort;
    this.isNetwork = isNetwork;
  }
}

/**
 * Validates external URLs (poster_url, backdrop_url, trailer_url) so unsafe
 * protocols such as javascript: are never placed in img[src] or a[href].
 */
export function sanitizeSafeUrl(rawUrl) {
  if (typeof rawUrl !== "string") return null;
  const trimmed = rawUrl.trim();
  if (!trimmed) return null;

  if (trimmed.startsWith("/") && !trimmed.startsWith("//")) {
    return trimmed;
  }
  if (trimmed.startsWith("./") || trimmed.startsWith("../")) {
    return trimmed;
  }

  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "https:" || parsed.protocol === "http:") {
      return parsed.href;
    }
  } catch {
    return null;
  }
  return null;
}

export function getAuthToken() {
  if (!CONFIG.FEATURES.ENABLE_AUTH) return null;
  try {
    return sessionStorage.getItem(AUTH_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getStoredUser() {
  if (!CONFIG.FEATURES.ENABLE_AUTH) return null;
  try {
    const raw = sessionStorage.getItem(AUTH_USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function setAuthSession(token, user) {
  try {
    if (token) sessionStorage.setItem(AUTH_TOKEN_KEY, token);
    if (user) sessionStorage.setItem(AUTH_USER_KEY, JSON.stringify(user));
  } catch {
    // Ignore storage quota limitations.
  }
}

export function clearAuthSession() {
  try {
    sessionStorage.removeItem(AUTH_TOKEN_KEY);
    sessionStorage.removeItem(AUTH_USER_KEY);
  } catch {
    // Ignore storage access errors.
  }
}

function buildApiUrl(path, queryParams = null) {
  const cleanPath = path.startsWith("/") ? path : `/${path}`;
  const url = new URL(`${CONFIG.API_BASE_URL}${cleanPath}`);

  if (queryParams) {
    for (const [key, value] of Object.entries(queryParams)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }
  return url.toString();
}

function parseRetryAfter(headerValue) {
  if (!headerValue) return null;
  const parsed = Number.parseInt(headerValue, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

async function requestJson(
  path,
  {
    method = "GET",
    query = null,
    body = null,
    signal = null,
    timeoutMs = CONFIG.REQUEST_TIMEOUT_MS,
    onSlowStart = null
  } = {}
) {
  if (signal?.aborted) {
    throw new ApiError("Request cancelled.", { code: "ABORTED", isAbort: true });
  }

  const controller = new AbortController();
  let timedOut = false;
  let abortedByCaller = false;
  let slowStartTriggered = false;

  const handleCallerAbort = () => {
    abortedByCaller = true;
    controller.abort();
  };

  if (signal) {
    signal.addEventListener("abort", handleCallerAbort, { once: true });
  }

  const timeoutTimer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const wakeTimer = setTimeout(() => {
    slowStartTriggered = true;
    if (typeof onSlowStart === "function") {
      onSlowStart(true);
    }
  }, CONFIG.WAKE_NOTICE_DELAY_MS);

  const headers = { Accept: "application/json" };
  if (body !== null) {
    headers["Content-Type"] = "application/json";
  }

  const token = getAuthToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  try {
    const response = await fetch(buildApiUrl(path, query), {
      method,
      headers,
      body: body !== null ? JSON.stringify(body) : undefined,
      signal: controller.signal
    });

    let payload = null;
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
    }

    if (!response.ok) {
      const detail =
        payload?.error?.message ||
        (typeof payload?.detail === "string" ? payload.detail : null);
      const errCode = payload?.error?.code || payload?.code || "HTTP_ERROR";

      if (response.status === 401 && CONFIG.FEATURES.ENABLE_AUTH) {
        clearAuthSession();
        throw new ApiError(
          detail || "Your session has expired. Please sign in again.",
          { status: 401, code: "UNAUTHORIZED" }
        );
      }

      if (response.status === 429) {
        const retryAfterSeconds = parseRetryAfter(response.headers.get("Retry-After"));
        const waitHint = retryAfterSeconds
          ? ` Please wait about ${retryAfterSeconds} seconds before retrying.`
          : " Please wait a moment before trying again.";
        throw new ApiError(
          `The recommendation service is receiving high traffic right now.${waitHint}`,
          { status: 429, code: "RATE_LIMITED", retryAfterSeconds }
        );
      }

      if (response.status >= 500) {
        throw new ApiError(
          "The recommendation server encountered an error. Please try again shortly.",
          { status: response.status, code: "SERVER_ERROR" }
        );
      }

      throw new ApiError(
        detail || `Request failed with status ${response.status}.`,
        { status: response.status, code: errCode }
      );
    }

    return payload;
  } catch (error) {
    if (error instanceof ApiError) throw error;

    if (abortedByCaller) {
      throw new ApiError("Request cancelled.", { code: "ABORTED", isAbort: true });
    }

    if (timedOut || error?.name === "AbortError") {
      throw new ApiError(
        "The server took too long to respond—it may still be waking up. Try again.",
        { code: "TIMEOUT", isTimeout: true }
      );
    }

    throw new ApiError(
      "Unable to reach the recommendation server. Verify FastAPI is running and CORS is enabled.",
      { code: "NETWORK_ERROR", isNetwork: true }
    );
  } finally {
    clearTimeout(timeoutTimer);
    clearTimeout(wakeTimer);
    if (signal) {
      signal.removeEventListener("abort", handleCallerAbort);
    }
    if (slowStartTriggered && typeof onSlowStart === "function") {
      onSlowStart(false);
    }
  }
}

/* ==========================================================================
   Mock Session Helpers (Active Only in MOCK_MODE)
   ========================================================================== */

const mockState = {
  user: getStoredUser(),
  ratings: new Map(),
  watchlist: new Set()
};

function waitWithAbort(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new ApiError("Request cancelled.", { code: "ABORTED", isAbort: true }));
      return;
    }
    const timer = setTimeout(() => {
      if (signal) signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);

    function onAbort() {
      clearTimeout(timer);
      reject(new ApiError("Request cancelled.", { code: "ABORTED", isAbort: true }));
    }

    if (signal) {
      signal.addEventListener("abort", onAbort, { once: true });
    }
  });
}

function normalizeBackendMovie(raw) {
  if (!raw) return null;
  return {
    movie_id: raw.movie_id,
    tmdb_id: raw.tmdb_id ?? null,
    title: raw.title,
    release_year: raw.release_year ?? raw.year ?? null,
    genres: Array.isArray(raw.genres) ? raw.genres : [],
    poster_url: raw.poster_url ?? null,
    backdrop_url: raw.backdrop_url ?? null,
    vote_average: raw.vote_average ?? raw.rating ?? null,
    vote_count: raw.vote_count ?? 0,
    similarity_score: raw.similarity_score ?? null,
    match_score: raw.match_score ?? null,
    match_reason: raw.match_reason ?? null,
    overview: raw.overview ?? null,
    runtime_minutes: raw.runtime_minutes ?? raw.runtime ?? null,
    trailer_url: raw.trailer_url ?? null,
    tagline: raw.tagline ?? null,
    attribution: raw.attribution ?? null,
    user_rating: raw.user_rating ?? null,
    in_watchlist: raw.in_watchlist ?? false
  };
}

/* ==========================================================================
   Public API Methods
   ========================================================================== */

export async function fetchGenres({ signal = null, onSlowStart = null } = {}) {
  if (CONFIG.FEATURES.MOCK_MODE) {
    await waitWithAbort(70, signal);
    const genres = new Set();
    for (const movie of MOCK_MOVIES) {
      for (const genre of movie.genres) genres.add(genre);
    }
    return { genres: Array.from(genres).sort() };
  }
  return requestJson("/api/v1/genres", { signal, onSlowStart });
}

export async function fetchPopularMovies({
  genre = "",
  limit = CONFIG.GRID_LIMIT,
  signal = null,
  onSlowStart = null
} = {}) {
  if (CONFIG.FEATURES.MOCK_MODE) {
    await waitWithAbort(140, signal);
    const filtered = genre
      ? MOCK_MOVIES.filter((m) => m.genres.includes(genre))
      : MOCK_MOVIES;
    const items = [...filtered]
      .sort((a, b) => (b.vote_average || 0) - (a.vote_average || 0))
      .slice(0, limit)
      .map((m) => toMockSummary(m));
    return { items, total: filtered.length, mode: "popularity" };
  }

  const data = await requestJson("/api/v1/movies/popular", {
    query: { genre, limit },
    signal,
    onSlowStart
  });
  return {
    items: (data?.items || []).map(normalizeBackendMovie),
    total: data?.total ?? 0,
    mode: data?.mode || "popularity"
  };
}

export async function searchMovies({
  query,
  genre = "",
  limit = CONFIG.SEARCH_LIMIT,
  signal = null,
  onSlowStart = null
} = {}) {
  const cleanQuery = (query || "").trim();
  if (!cleanQuery) {
    return { query: "", items: [], search_engine: "local" };
  }

  if (CONFIG.FEATURES.MOCK_MODE) {
    await waitWithAbort(110, signal);
    const pool = genre
      ? MOCK_MOVIES.filter((m) => m.genres.includes(genre))
      : MOCK_MOVIES;
    const items = pool
      .map((movie) => ({ movie, score: computeTrigramScore(cleanQuery, movie.title) }))
      .filter((entry) => entry.score >= 0.2)
      .sort((a, b) => b.score - a.score)
      .slice(0, limit)
      .map((entry) => toMockSummary(entry.movie));
    return { query: cleanQuery, items, search_engine: "pg_trgm" };
  }

  const fetchLimit = genre ? Math.min(20, Math.max(limit, 20)) : Math.min(20, limit);
  const data = await requestJson("/api/v1/movies/search", {
    query: { q: cleanQuery, limit: fetchLimit },
    signal,
    timeoutMs: CONFIG.SEARCH_TIMEOUT_MS,
    onSlowStart
  });
  let items = (data?.results || data?.items || []).map(normalizeBackendMovie);
  if (genre) {
    items = items.filter((m) => m.genres.includes(genre));
  }
  return {
    query: data?.query || cleanQuery,
    items: items.slice(0, limit),
    search_engine: data?.search_engine || "local"
  };
}

export async function fetchMovieDetail(
  movieId,
  { signal = null, onSlowStart = null } = {}
) {
  if (CONFIG.FEATURES.MOCK_MODE) {
    await waitWithAbort(90, signal);
    const match = MOCK_MOVIES.find((m) => m.movie_id === Number(movieId));
    if (!match) {
      throw new ApiError("Movie not found.", { status: 404, code: "NOT_FOUND" });
    }
    return {
      ...toMockSummary(match),
      overview: match.overview,
      runtime_minutes: match.runtime_minutes,
      trailer_url: match.trailer_url,
      tagline: match.tagline,
      user_rating: mockState.ratings.get(match.movie_id) ?? null,
      in_watchlist: mockState.watchlist.has(match.movie_id)
    };
  }

  const data = await requestJson(`/api/v1/movies/${encodeURIComponent(movieId)}`, {
    signal,
    onSlowStart
  });
  return normalizeBackendMovie(data);
}

export async function fetchRecommendations(
  movieId,
  {
    mode = "content",
    genre = "",
    limit = CONFIG.RECOMMENDATION_LIMIT,
    signal = null,
    onSlowStart = null
  } = {}
) {
  if (CONFIG.FEATURES.MOCK_MODE) {
    await waitWithAbort(150, signal);
    const seed = MOCK_MOVIES.find((m) => m.movie_id === Number(movieId));
    if (!seed) {
      throw new ApiError("Seed movie not found.", { status: 404, code: "NOT_FOUND" });
    }

    const items = MOCK_MOVIES.filter((m) => {
      if (m.movie_id === seed.movie_id) return false;
      if (genre && !m.genres.includes(genre)) return false;
      return true;
    })
      .map((cand) => ({ cand, sim: computeMockSimilarity(seed, cand, mode) }))
      .sort((a, b) => b.sim.score - a.sim.score)
      .slice(0, limit)
      .map(({ cand, sim }) =>
        toMockSummary(cand, {
          similarity_score: sim.score,
          match_reason: sim.reason
        })
      );

    return {
      seed_movie: toMockSummary(seed),
      mode,
      items
    };
  }

  const fetchLimit = genre ? Math.min(40, Math.max(limit, 36)) : Math.min(40, limit);
  const data = await requestJson(
    `/api/v1/movies/${encodeURIComponent(movieId)}/recommendations`,
    {
      query: { mode, limit: fetchLimit },
      signal,
      onSlowStart
    }
  );
  let items = (data?.results || data?.items || []).map(normalizeBackendMovie);
  if (genre) {
    items = items.filter((m) => m.genres.includes(genre));
  }
  return {
    seed_movie: normalizeBackendMovie(data?.base_movie || data?.seed_movie),
    mode: data?.mode_used || data?.mode || mode,
    fallback_applied: Boolean(data?.fallback_applied),
    items: items.slice(0, limit)
  };
}

export async function loginUser({ email, password, onSlowStart = null }) {
  if (CONFIG.FEATURES.MOCK_MODE) {
    await waitWithAbort(140, null);
    if (!email || !password || password.length < 6) {
      throw new ApiError("Enter a valid email and password (minimum 6 characters).", {
        status: 400,
        code: "INVALID_CREDENTIALS"
      });
    }
    const user = { id: 1, username: email.split("@")[0] || "Viewer", email };
    mockState.user = user;
    setAuthSession("mock-session-token", user);
    return { access_token: "mock-session-token", token_type: "bearer", user };
  }

  const data = await requestJson("/api/v1/auth/login", {
    method: "POST",
    body: { email, password },
    onSlowStart
  });
  setAuthSession(data.access_token, data.user);
  return data;
}

export async function registerUser({ username, email, password, onSlowStart = null }) {
  if (CONFIG.FEATURES.MOCK_MODE) {
    await waitWithAbort(140, null);
    if (!username || !email || !password || password.length < 6) {
      throw new ApiError("Complete all fields (password minimum 6 characters).", {
        status: 400,
        code: "VALIDATION_ERROR"
      });
    }
    const user = { id: 1, username: username.trim(), email };
    mockState.user = user;
    setAuthSession("mock-session-token", user);
    return { access_token: "mock-session-token", token_type: "bearer", user };
  }

  const data = await requestJson("/api/v1/auth/register", {
    method: "POST",
    body: { username, email, password },
    onSlowStart
  });
  setAuthSession(data.access_token, data.user);
  return data;
}

export async function submitMovieRating(movieId, rating, { onSlowStart = null } = {}) {
  const numericId = Number(movieId);
  const numericRating = Number(rating);

  if (CONFIG.FEATURES.MOCK_MODE) {
    await waitWithAbort(90, null);
    mockState.ratings.set(numericId, numericRating);
    return { movie_id: numericId, rating: numericRating, updated_at: new Date().toISOString() };
  }

  return requestJson(`/api/v1/users/me/ratings/${encodeURIComponent(numericId)}`, {
    method: "PUT",
    body: { rating: numericRating },
    onSlowStart
  });
}

export async function fetchWatchlist({ signal = null, onSlowStart = null } = {}) {
  if (CONFIG.FEATURES.MOCK_MODE) {
    await waitWithAbort(90, signal);
    const items = MOCK_MOVIES.filter((m) => mockState.watchlist.has(m.movie_id)).map((m) =>
      toMockSummary(m)
    );
    return { items };
  }

  const data = await requestJson("/api/v1/users/me/watchlist", { signal, onSlowStart });
  return { items: (data?.items || []).map(normalizeBackendMovie) };
}

export async function toggleWatchlistItem(movieId, shouldSave, { onSlowStart = null } = {}) {
  const numericId = Number(movieId);

  if (CONFIG.FEATURES.MOCK_MODE) {
    await waitWithAbort(90, null);
    if (shouldSave) {
      mockState.watchlist.add(numericId);
    } else {
      mockState.watchlist.delete(numericId);
    }
    return { movie_id: numericId, in_watchlist: shouldSave };
  }

  return requestJson(`/api/v1/users/me/watchlist/${encodeURIComponent(numericId)}`, {
    method: shouldSave ? "PUT" : "DELETE",
    onSlowStart
  });
}
