// The small line in a tile, on the Live map and the usage pages.
import { useId } from "react";
import { toned } from "./metal/tones";
import { Bead, Wire, WirePaints } from "./metal/Wire";

const LINE = { width: 96, height: 28 };
// For the better, for the worse, and for no change to speak of.
const COLOURS = { good: "band-ok", bad: "band-red", "": "muted" };

interface SmallLineProps {
  values: (number | null)[];
  tone?: keyof typeof COLOURS;
  colour?: string; // the name of a CSS variable, where a line says neither better nor worse
  stretch?: boolean; // as wide as its box, without the dot at its end, which would be stretched too
}

// A part with nothing to say has no point, and the line goes on to the next one.
export function SmallLine({ values, tone = "", colour = COLOURS[tone], stretch }: SmallLineProps) {
  const id = useId();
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
  // Stretched, there's no dot, so a value alone is a short flat line.
  if (stretch && points.length === 1) {
    const [[x, y]] = points;
    const end = Math.min(LINE.width - 2, Number(x) + 8);
    points.splice(0, 1, [(end - 8).toFixed(1), y], [end.toFixed(1), y]);
  }
  const drawn = points.map((point) => point.join(",")).join(" ");

  return (
    <svg
      className={`small-line ${tone}`}
      width={stretch ? "100%" : LINE.width}
      height={LINE.height}
      viewBox={`0 0 ${LINE.width} ${LINE.height}`}
      preserveAspectRatio={stretch ? "none" : "xMaxYMax"} // in a narrow tile it gets smaller and stays at the right
      aria-hidden="true"
    >
      <g className="toned" style={toned(colour)}>
        <WirePaints id={id} period={50} />
        {/* Keyed by its points, so another line is traced anew. */}
        <g key={drawn} className="sweep">
          <Wire id={id} points={drawn} thick={2.8} />
          {last && !stretch && <Bead id={id} x={Number(last[0])} y={Number(last[1])} size={2.8} />}
        </g>
      </g>
    </svg>
  );
}
