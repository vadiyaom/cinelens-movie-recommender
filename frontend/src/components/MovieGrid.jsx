import { MovieCard } from "./MovieCard.jsx";
import { SkeletonGrid } from "./SkeletonGrid.jsx";
import { EmptyState } from "./StatusBanners.jsx";

export function MovieGrid({
  movies,
  isLoading,
  errorMessage,
  viewType,
  searchQuery,
  onOpenDetail,
  onFindSimilar,
  onReset
}) {
  if (isLoading) {
    return <SkeletonGrid count={12} />;
  }

  if (movies.length === 0) {
    if (errorMessage) {
      return null;
    }
    return (
      <EmptyState
        viewType={viewType}
        searchQuery={searchQuery}
        onReset={onReset}
      />
    );
  }

  return (
    <div className="movie-grid" aria-busy="false">
      {movies.map((movie) => (
        <MovieCard
          key={movie.movie_id}
          movie={movie}
          onOpenDetail={onOpenDetail}
          onFindSimilar={onFindSimilar}
        />
      ))}
    </div>
  );
}
