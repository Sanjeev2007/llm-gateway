// The small line in a tile, on the Live map and the usage pages. Each page's styles colour it.
const LINE = { width: 96, height: 28 };

interface SmallLineProps {
  values: (number | null)[];
  tone?: "good" | "bad" | "";
  stretch?: boolean; // as wide as its box, without the dot at its end, which would be stretched too
}

// A part with nothing to say has no point, and the line goes on to the next one.
export function SmallLine({ values, tone = "", stretch }: SmallLineProps) {
  const known = values.filter((value) => value !== null);
  const least = Math.min(...known);
  const range = Math.max(...known) - least || 1;
  const points = values.flatMap((value, i) => {
    if (value === null) return [];
    const x = (i * (LINE.width - 4)) / Math.max(1, values.length - 1) + 2;
    const y = LINE.height - 3 - ((value - least) / range) * (LINE.height - 6);
    return [[x.toFixed(1), y.toFixed(1)]];
  });
  const last = points.at(-1);

  return (
    <svg
      className={`small-line ${tone}`}
      width={stretch ? "100%" : LINE.width}
      height={LINE.height}
      viewBox={stretch ? `0 0 ${LINE.width} ${LINE.height}` : undefined}
      preserveAspectRatio={stretch ? "none" : undefined}
      aria-hidden="true"
    >
      <polyline points={points.map((point) => point.join(",")).join(" ")} />
      {last && !stretch && <circle cx={last[0]} cy={last[1]} r="2.5" />}
    </svg>
  );
}
