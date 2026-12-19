import { CONFIG } from "../config.js";

export function Footer() {
  return (
    <footer className="site-footer">
      <div className="container footer-inner">
        <div className="tmdb-attribution">
          <div className="tmdb-logo-slot" aria-label="Metadata source attribution">
            <svg
              viewBox="0 0 120 24"
              width="96"
              height="20"
              role="img"
              aria-label="OMDb"
              className="tmdb-placeholder-logo"
            >
              <rect
                x="0.5"
                y="0.5"
                width="119"
                height="23"
                rx="4"
                fill="none"
                stroke="currentColor"
                strokeOpacity="0.35"
              />
              <text
                x="60"
                y="15.5"
                textAnchor="middle"
                fill="currentColor"
                fontSize="11"
                fontWeight="700"
                letterSpacing="2.2"
              >
                OMDb
              </text>
            </svg>
          </div>
          <p className="attribution-copy">
            Movie metadata powered by the OMDb API (with optional poster artwork
            via Fanart.tv) and MovieLens.
          </p>
        </div>

        <p className="footer-meta">
          <span>Powered by FastAPI &amp; MovieLens</span>
          {CONFIG.FEATURES.MOCK_MODE && (
            <span className="mock-pill">Preview Mock Mode</span>
          )}
        </p>
      </div>
    </footer>
  );
}
