import "./tables.css";

// v5's grey loading look: empty cards with a shimmer where the page's cards will be.
export function LoadingCards({ count = 1 }: { count?: number }) {
  return (
    <div role="status" aria-label="Loading">
      {Array.from({ length: count }, (_, card) => (
        <div key={card} className="card section skeleton" />
      ))}
    </div>
  );
}
