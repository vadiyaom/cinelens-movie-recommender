export function WakeBanner({ visible }) {
  if (!visible) return null;

  return (
    <div className="status-banner status-banner-wake" role="status">
      <span className="wake-dot" aria-hidden="true" />
      <p className="status-banner-text">
        Waking recommendation server—first load may take a moment…
      </p>
    </div>
  );
}

export function ErrorAlert({ message, canRetry, onRetry, onDismiss }) {
  if (!message) return null;

  return (
    <div className="status-banner status-banner-error" role="alert">
      <p className="status-banner-text">{message}</p>
      <div className="status-banner-actions">
        {canRetry && (
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={onRetry}
          >
            Retry
          </button>
        )}
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={onDismiss}
          aria-label="Dismiss error message"
        >
          Dismiss
        </button>
      </div>
    </div>
  );
}

export function EmptyState({ viewType, searchQuery, onReset }) {
  let title = "No movies matched this filter";
  let message = "Try selecting another genre or reset to popular picks.";

  if (viewType === "search") {
    title = `No movies matched "${searchQuery}"`;
    message =
      "Try a different spelling, clear your genre filter, or return to popular picks.";
  } else if (viewType === "watchlist") {
    title = "Your watchlist is empty";
    message = "Open any movie card and add titles to see them here.";
  }

  return (
    <div className="empty-state">
      <div className="empty-icon" aria-hidden="true">
        <svg
          viewBox="0 0 24 24"
          width="38"
          height="38"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.5-3.5M8.5 11h5" />
        </svg>
      </div>
      <h2 className="empty-title">{title}</h2>
      <p className="empty-message">{message}</p>
      <button type="button" className="btn btn-primary" onClick={onReset}>
        Browse Popular Movies
      </button>
    </div>
  );
}
