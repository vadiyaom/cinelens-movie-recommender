/**
 * Curated mock dataset and local similarity helpers used ONLY when
 * CONFIG.FEATURES.MOCK_MODE is enabled for standalone frontend previews.
 */
export const MOCK_MOVIES = [
  {
    movie_id: 79132,
    tmdb_id: 27205,
    title: "Inception",
    release_year: 2010,
    genres: ["Action", "Sci-Fi", "Thriller"],
    tags: ["dreams", "heist", "subconscious", "mind-bending", "nolan", "layered"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.4,
    runtime_minutes: 148,
    tagline: "Your mind is the scene of the crime.",
    overview:
      "A skilled specialist in dream extraction is offered a chance to regain his past life by planting an original idea deep inside a target's subconscious.",
    trailer_url: "https://www.themoviedb.org/movie/27205"
  },
  {
    movie_id: 2571,
    tmdb_id: 603,
    title: "The Matrix",
    release_year: 1999,
    genres: ["Action", "Sci-Fi"],
    tags: ["simulation", "cyberpunk", "reality", "philosophy", "mind-bending"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.2,
    runtime_minutes: 136,
    tagline: "Free your mind.",
    overview:
      "A software engineer uncovers the truth behind perceived reality and joins a hidden resistance navigating between digital illusions and the real world.",
    trailer_url: "https://www.themoviedb.org/movie/603"
  },
  {
    movie_id: 109487,
    tmdb_id: 157336,
    title: "Interstellar",
    release_year: 2014,
    genres: ["Adventure", "Drama", "Sci-Fi"],
    tags: ["space", "relativity", "time", "nolan", "exploration", "family"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.4,
    runtime_minutes: 169,
    tagline: "Mankind was born on Earth. It was never meant to die here.",
    overview:
      "As Earth's climate falters, a former pilot and a team of researchers journey through a newly discovered wormhole in search of a habitable home for humanity.",
    trailer_url: "https://www.themoviedb.org/movie/157336"
  },
  {
    movie_id: 164179,
    tmdb_id: 329865,
    title: "Arrival",
    release_year: 2016,
    genres: ["Drama", "Mystery", "Sci-Fi"],
    tags: ["linguistics", "first-contact", "time", "memory", "atmospheric"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 7.6,
    runtime_minutes: 116,
    tagline: "Why are they here?",
    overview:
      "When mysterious spacecraft touch down across the globe, a linguistics professor is recruited to decipher their language before global tensions escalate.",
    trailer_url: "https://www.themoviedb.org/movie/329865"
  },
  {
    movie_id: 176371,
    tmdb_id: 335984,
    title: "Blade Runner 2049",
    release_year: 2017,
    genres: ["Drama", "Mystery", "Sci-Fi"],
    tags: ["cyberpunk", "noir", "identity", "atmospheric", "future"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 7.6,
    runtime_minutes: 164,
    tagline: "The key to the future is finally unearthed.",
    overview:
      "A young investigator uncovers a long-buried secret that leads him on a quest across a rain-soaked future landscape to find a missing predecessor.",
    trailer_url: "https://www.themoviedb.org/movie/335984"
  },
  {
    movie_id: 74458,
    tmdb_id: 11324,
    title: "Shutter Island",
    release_year: 2010,
    genres: ["Drama", "Mystery", "Thriller"],
    tags: ["psychological", "island", "memory", "twist", "noir"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.2,
    runtime_minutes: 138,
    tagline: "Some places never let you go.",
    overview:
      "In 1954, a federal marshal travels to an isolated island facility to investigate a patient's disappearance, only to confront unsettling mysteries.",
    trailer_url: null
  },
  {
    movie_id: 48780,
    tmdb_id: 1124,
    title: "The Prestige",
    release_year: 2006,
    genres: ["Drama", "Mystery", "Thriller"],
    tags: ["illusion", "rivalry", "nolan", "twist", "period"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.2,
    runtime_minutes: 130,
    tagline: "Are you watching closely?",
    overview:
      "Two stage magicians in turn-of-the-century London become locked in an escalating rivalry to craft the ultimate theatrical illusion.",
    trailer_url: "https://www.themoviedb.org/movie/1124"
  },
  {
    movie_id: 4226,
    tmdb_id: 77,
    title: "Memento",
    release_year: 2000,
    genres: ["Mystery", "Thriller"],
    tags: ["memory", "non-linear", "nolan", "noir", "twist"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.2,
    runtime_minutes: 113,
    tagline: "Some memories are best forgotten.",
    overview:
      "Living with short-term memory loss, an investigator relies on handwritten notes and instant photographs as he pieces together clues in reverse order.",
    trailer_url: null
  },
  {
    movie_id: 5618,
    tmdb_id: 129,
    title: "Spirited Away",
    release_year: 2001,
    genres: ["Adventure", "Animation", "Fantasy"],
    tags: ["studio-ghibli", "folklore", "coming-of-age", "magic", "journey"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.5,
    runtime_minutes: 125,
    tagline: null,
    overview:
      "During her family's move to the suburbs, a ten-year-old girl wanders into a realm ruled by spirits and must summon courage to rescue her parents.",
    trailer_url: "https://www.themoviedb.org/movie/129"
  },
  {
    movie_id: 195159,
    tmdb_id: 324857,
    title: "Spider-Man: Into the Spider-Verse",
    release_year: 2018,
    genres: ["Action", "Adventure", "Animation", "Sci-Fi"],
    tags: ["multiverse", "coming-of-age", "stylized", "superhero"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.4,
    runtime_minutes: 117,
    tagline: "More than one wears the mask.",
    overview:
      "A Brooklyn teenager discovers parallel dimensions and teams up with counterparts from across the multiverse to safeguard reality.",
    trailer_url: "https://www.themoviedb.org/movie/324857"
  },
  {
    movie_id: 318,
    tmdb_id: 278,
    title: "The Shawshank Redemption",
    release_year: 1994,
    genres: ["Crime", "Drama"],
    tags: ["friendship", "hope", "classic", "redemption"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.7,
    runtime_minutes: 142,
    tagline: "Fear can hold you prisoner. Hope can set you free.",
    overview:
      "Over decades behind bars, two resilient friends find quiet dignity, purpose, and enduring hope through acts of shared humanity.",
    trailer_url: "https://www.themoviedb.org/movie/278"
  },
  {
    movie_id: 202439,
    tmdb_id: 496243,
    title: "Parasite",
    release_year: 2019,
    genres: ["Comedy", "Drama", "Thriller"],
    tags: ["satire", "class", "ensemble", "twist", "oscar"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.5,
    runtime_minutes: 133,
    tagline: "Act like you own the place.",
    overview:
      "An enterprising family gradually intertwines their daily lives with a wealthy household, setting off an unpredictable chain of comic and tense surprises.",
    trailer_url: "https://www.themoviedb.org/movie/496243"
  },
  {
    movie_id: 112552,
    tmdb_id: 244786,
    title: "Whiplash",
    release_year: 2014,
    genres: ["Drama"],
    tags: ["music", "jazz", "ambition", "mentor", "intense"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.4,
    runtime_minutes: 107,
    tagline: "The road to greatness can take you to the edge.",
    overview:
      "An ambitious young jazz drummer enrolls at an elite music conservatory and tests his limits under an uncompromising bandleader.",
    trailer_url: "https://www.themoviedb.org/movie/244786"
  },
  {
    movie_id: 109374,
    tmdb_id: 120467,
    title: "The Grand Budapest Hotel",
    release_year: 2014,
    genres: ["Adventure", "Comedy", "Drama"],
    tags: ["wes-anderson", "whimsical", "hotel", "period", "ensemble"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.1,
    runtime_minutes: 100,
    tagline: null,
    overview:
      "At a storied European mountainside hotel between the wars, a devoted concierge and his trusted lobby boy embark on a brisk caper over a priceless painting.",
    trailer_url: "https://www.themoviedb.org/movie/120467"
  },
  {
    movie_id: 4973,
    tmdb_id: 194,
    title: "Amelie",
    release_year: 2001,
    genres: ["Comedy", "Romance"],
    tags: ["paris", "whimsical", "feel-good", "love"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 7.9,
    runtime_minutes: 122,
    tagline: "She'll change your life.",
    overview:
      "An imaginative young waitress in Montmartre quietly orchestrates small moments of joy for the people around her while seeking connection of her own.",
    trailer_url: null
  },
  {
    movie_id: 115713,
    tmdb_id: 264660,
    title: "Ex Machina",
    release_year: 2014,
    genres: ["Drama", "Sci-Fi", "Thriller"],
    tags: ["ai", "turing-test", "isolated", "minimalist", "philosophy"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 7.6,
    runtime_minutes: 108,
    tagline: null,
    overview: null,
    trailer_url: null
  },
  {
    movie_id: 122882,
    tmdb_id: 76341,
    title: "Mad Max: Fury Road",
    release_year: 2015,
    genres: ["Action", "Adventure", "Sci-Fi"],
    tags: ["chase", "desert", "practical-effects", "high-octane"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 7.6,
    runtime_minutes: 120,
    tagline: "What a lovely day.",
    overview:
      "Across a sun-scorched wasteland, an unlikely alliance races an armored rig toward distant green lands in a relentless test of endurance.",
    trailer_url: "https://www.themoviedb.org/movie/76341"
  },
  {
    movie_id: 58559,
    tmdb_id: 155,
    title: "The Dark Knight",
    release_year: 2008,
    genres: ["Action", "Crime", "Drama", "Thriller"],
    tags: ["nolan", "gotham", "superhero", "noir", "intense"],
    poster_url: null,
    backdrop_url: null,
    vote_average: 8.5,
    runtime_minutes: 152,
    tagline: "Welcome to a world without rules.",
    overview:
      "A masked protector faces a towering moral dilemma when a cunning adversary pushes Gotham City's institutions and citizens to their limits.",
    trailer_url: "https://www.themoviedb.org/movie/155"
  }
];

function buildTrigrams(text) {
  const padded = `  ${text.toLowerCase().replace(/[^a-z0-9\s]/g, " ").trim()}  `;
  const grams = new Set();
  for (let i = 0; i <= padded.length - 3; i += 1) {
    grams.add(padded.slice(i, i + 3));
  }
  return grams;
}

export function computeTrigramScore(query, title) {
  const qNorm = query.toLowerCase().trim();
  const tNorm = title.toLowerCase();
  if (!qNorm) return 0;
  if (tNorm === qNorm) return 1.0;
  if (tNorm.startsWith(qNorm)) return 0.94;
  if (tNorm.includes(qNorm)) return 0.85;

  const qGrams = buildTrigrams(qNorm);
  const tGrams = buildTrigrams(tNorm);
  let shared = 0;
  for (const gram of qGrams) {
    if (tGrams.has(gram)) shared += 1;
  }
  const union = qGrams.size + tGrams.size - shared;
  return union > 0 ? shared / union : 0;
}

export function computeMockSimilarity(seed, candidate, mode = "content") {
  const seedFeatures = new Set([
    ...seed.genres.map((g) => `g:${g}`),
    ...(seed.tags || []).map((t) => `t:${t}`)
  ]);
  const candFeatures = new Set([
    ...candidate.genres.map((g) => `g:${g}`),
    ...(candidate.tags || []).map((t) => `t:${t}`)
  ]);

  let overlap = 0;
  const sharedGenres = [];
  for (const feat of seedFeatures) {
    if (candFeatures.has(feat)) {
      overlap += feat.startsWith("g:") ? 1.4 : 1.0;
      if (feat.startsWith("g:")) {
        sharedGenres.push(feat.slice(2));
      }
    }
  }

  const denom = Math.sqrt(seedFeatures.size * candFeatures.size) || 1;
  let score = Math.min(0.98, overlap / denom);

  if (mode === "hybrid" || mode === "vector") {
    const qualityBoost = ((candidate.vote_average || 7.0) - 7.0) * 0.03;
    score = Math.min(0.99, Math.max(0.1, score * 0.9 + qualityBoost + 0.08));
  }

  return {
    score: Number(score.toFixed(2)),
    reason: sharedGenres.length
      ? `Shared genres: ${sharedGenres.join(", ")}`
      : "Thematic and stylistic match"
  };
}

export function toMockSummary(movie, extras = {}) {
  return {
    movie_id: movie.movie_id,
    tmdb_id: movie.tmdb_id,
    title: movie.title,
    release_year: movie.release_year,
    genres: [...movie.genres],
    poster_url: movie.poster_url,
    backdrop_url: movie.backdrop_url,
    vote_average: movie.vote_average,
    similarity_score: extras.similarity_score ?? null,
    match_reason: extras.match_reason ?? null
  };
}
