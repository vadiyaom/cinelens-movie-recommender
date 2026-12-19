export function SkeletonGrid({ count = 12 }) {
  return (
    <div className="movie-grid" aria-busy="true" aria-label="Loading movies">
      {Array.from({ length: count }, (_, idx) => (
        <div key={idx} className="skeleton-card" aria-hidden="true">
          <div className="skeleton-poster shimmer" />
          <div className="skeleton-body">
            <div className="skeleton-line shimmer" />
            <div className="skeleton-line skeleton-line-short shimmer" />
          </div>
        </div>
      ))}
    </div>
  );
}
