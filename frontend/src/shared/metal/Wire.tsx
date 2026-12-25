// A graph's line as polished wire: lit along its upper side, dark along its lower one, and brighter in some places than
// in others. A lone value is a small bead of the same metal.
import { HOT, LIT, RICH, Stops, type Stop } from "./tones";
import "./wire.css";

const WHITE = "#fff";

// How the light changes along a wire. It repeats, each time mirrored.
const BODY: Stop[] = [
  [0, RICH],
  [0.36, LIT],
  [0.5, HOT],
  [0.56, LIT],
  [0.7, RICH],
  [1, RICH],
];
const CORE: Stop[] = [
  [0, WHITE, 0.3],
  [0.3, WHITE, 0.5],
  [0.5, WHITE, 1],
  [0.58, WHITE, 0.5],
  [0.72, WHITE, 0.25],
  [1, WHITE, 0.3],
];
const BEAD: Stop[] = [
  [0, WHITE],
  [0.25, HOT],
  [0.5, LIT],
  [1, RICH],
];

/** The paints of the wires and beads with this id, inside an element with a colour. `period`: from one light to the next. */
export function WirePaints({ id, period }: { id: string; period: number }) {
  // Measured in the drawing's own units: a flat line has no height, and a gradient of its box would then draw nothing.
  const along = {
    gradientUnits: "userSpaceOnUse",
    x1: 0,
    y1: 0,
    x2: period,
    y2: period / 5,
    spreadMethod: "reflect",
  } as const;
  return (
    <defs>
      <linearGradient id={`${id}-body`} {...along}>
        <Stops stops={BODY} />
      </linearGradient>
      <linearGradient id={`${id}-core`} {...along}>
        <Stops stops={CORE} />
      </linearGradient>
      <radialGradient id={`${id}-bead`} cx={0.62} cy={0.32} r={0.7}>
        <Stops stops={BEAD} />
      </radialGradient>
    </defs>
  );
}

/** The wire through these points, each "x,y". The whole of it is as far above the line as below it. */
export function Wire({ id, points, thick }: { id: string; points: string; thick: number }) {
  // `wide` and `up` are parts of the wire's thickness.
  const stroke = (paint: string, wide: number, up: number) => (
    <polyline
      points={points}
      strokeWidth={thick * wide}
      stroke={`url("#${id}-${paint}")`}
      transform={`translate(0 ${-thick * up})`}
    />
  );
  return (
    <g className="wire">
      <polyline className="under" points={points} strokeWidth={thick} />
      {stroke("body", 0.62, 0.1)}
      {stroke("core", 0.24, 0.22)}
    </g>
  );
}

export const Bead = ({ id, x, y, size }: { id: string; x: number; y: number; size: number }) => (
  <circle className="bead" cx={x} cy={y} r={size} fill={`url("#${id}-bead")`} />
);
