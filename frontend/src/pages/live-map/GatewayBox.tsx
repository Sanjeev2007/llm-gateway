// The gateway: all bands narrow into one steel bar inside its box, and open again as answered, failed and refused.
import { formatCount } from "../../shared/formatCount";
import { HEIGHT, type DrawnBand } from "./shapes";
import { DEEP, HOT, LIT, Pool, RICH, Stops, toned, type Stop } from "../../shared/metal/tones";

export const BOX_WIDTH = 96;
const LEAST = 80; // the height that its name, the bar and two lines of text need
const BAR = 7; // how thick the steel bar is

const totalOf = (bands: DrawnBand[]) => bands.reduce((total, { shape }) => total + shape.height, 0);

/** Where everything in the box is. `x` is its left edge, `left` and `right` are the bands that meet it. */
export function waistOf(x: number, left: DrawnBand[], right: DrawnBand[]) {
  // As high as the thicker side: deleted apps' requests have a band on the right only.
  const height = Math.max(totalOf(left) + 16, totalOf(right) + 16, LEAST);
  const barTop = HEIGHT / 2 - 7 - BAR / 2; // a little above the middle, as there's more text under it
  // From -1 for a low box to 1 for a high one. In a low one the bands narrow sooner, so that a long number has room.
  const size = Math.max(-1, Math.min(1, (height - 297) / 220));
  const reach = 25 + (size < 0 ? 8 : 1) * size;
  const barFrom = x + reach;
  const barTo = x + BOX_WIDTH - reach;

  // How one side's bands narrow, from their place at the box's edge to their share of the bar.
  const fan = (bands: DrawnBand[], edge: number, bar: number) => {
    const start = bands.length ? Math.min(...bands.map((band) => topAtBox(band, edge))) : 0;
    const bend = edge + (bar - edge) * (0.4 + 0.1 * size);
    const perPixel = BAR / totalOf(bands);
    const part = (top: number, thick: number) => {
      const barY = barTop + (top - start) * perPixel;
      const barEnd = barY + thick * perPixel;
      return (
        `M${edge} ${top}C${bend} ${top} ${bend} ${barY} ${bar} ${barY}V${barEnd}` +
        `C${bend} ${barEnd} ${bend} ${top + thick} ${edge} ${top + thick}Z`
      );
    };
    return { part, whole: bands.length ? part(start, totalOf(bands)) : "" };
  };

  return {
    x,
    top: (HEIGHT - height) / 2,
    height,
    textGap: Math.min(7, height / 60) + Math.max(0, size) * 20, // between the bar and the words
    barFrom,
    barTo,
    barTop,
    left: fan(left, x, barFrom),
    right: fan(right, x + BOX_WIDTH, barTo),
    bar: `M${barFrom} ${barTop}H${barTo}V${barTop + BAR}H${barFrom}Z`,
  };
}

export type Waist = ReturnType<typeof waistOf>;

const topAtBox = ({ shape }: DrawnBand, edge: number) => (shape.x2 === edge ? shape.y2 : shape.y1);

// From the box's edge to the bar, where every colour turns into steel.
const TO_STEEL: Stop[] = [
  [0, DEEP],
  [0.1, RICH],
  [0.2, HOT],
  [0.3, LIT],
  [0.44, RICH],
  [0.52, DEEP],
  [0.62, RICH],
  [0.76, LIT],
  [0.92, HOT],
  [1, "#c9d0da"],
];
const STEEL: Stop[] = [
  [0, "#6b727e"],
  [0.16, "#f4f6fa"],
  [0.34, "#c9d0da"],
  [0.55, "#6b727e"],
  [0.8, "#2a2e35"],
  [0.92, "#5b616c"],
  [1, "#aab2bf"],
];
const BACK: Stop[] = [
  [0, "var(--box-1)"],
  [0.5, "var(--box-0)"],
  [0.8, "var(--box-1)"],
  [1, "var(--box-2)"],
];
const RIM: Stop[] = [
  [0, "var(--box-rim)"],
  [0.12, "var(--box-rim-dim)"],
  [0.6, "var(--box-rim-dim)"],
  [0.8, "var(--box-rim)"],
  [0.95, "var(--box-rim-lit)"],
  [1, "var(--box-rim)"],
];
const UPPER_POOL: Stop[] = [
  [0, "var(--box-pool)", 0.62],
  [0.3, "var(--box-pool)", 0.34],
  [0.65, "var(--box-pool)", 0.1],
  [1, "var(--box-pool)", 0],
];
const LOWER_POOL: Stop[] = [
  [0, "var(--box-pool)", 0.4],
  [0.35, "var(--box-pool)", 0.2],
  [0.7, "var(--box-pool)", 0.05],
  [1, "var(--box-pool)", 0],
];
const SHADE: Stop[] = [
  [0, "#000", 0.35],
  [0.2, "#000", 0],
  [0.42, "#000", 0.12],
  [0.62, "#000", 0.5],
  [0.8, "#000", 0.05],
  [1, "#000", 0.4],
];

interface BoxProps {
  id: string; // unique on the page
  waist: Waist;
  left: DrawnBand[];
  right: DrawnBand[];
  requests: number;
  pointed: string | null; // the row whose band shines in the box too
}

export function GatewayBox({ id, waist, left, right, requests, pointed }: BoxProps) {
  const { x, top, height, textGap, barFrom, barTo, barTop } = waist;
  const end = x + BOX_WIDTH;
  const bottom = top + height;
  const centre = x + BOX_WIDTH / 2;
  const count = formatCount(requests);
  // A long number gets smaller letters, and more so in a high box, where the bands stay close to it.
  const numberSize = Math.min(16, (height < 200 ? 118 : 100) / count.length);
  const box = { x, y: top, width: BOX_WIDTH, height, rx: 10 };
  const corners = { gradientUnits: "userSpaceOnUse", x1: x, y1: bottom, x2: end, y2: top } as const;
  return (
    <>
      <defs>
        <linearGradient id={`${id}-back`} {...corners}>
          <Stops stops={BACK} />
        </linearGradient>
        <linearGradient id={`${id}-rim`} {...corners}>
          <Stops stops={RIM} />
        </linearGradient>
        <linearGradient id={`${id}-bar`} x1={0} y1={0} x2={0} y2={1}>
          <Stops stops={STEEL} />
        </linearGradient>
        <linearGradient id={`${id}-shade`} gradientUnits="userSpaceOnUse" x1={0} y1={top} x2={0} y2={bottom}>
          <Stops stops={SHADE} />
        </linearGradient>
        <Pool
          id={`${id}-upper`}
          at={[end - 20, top + height * 0.12]}
          size={[84, Math.min(40, height * 0.18)]}
          turn={-28}
          stops={UPPER_POOL}
        />
        <Pool
          id={`${id}-lower`}
          at={[x + 30, bottom - height * 0.06]}
          size={[84, Math.min(34, height * 0.14)]}
          turn={-18}
          stops={LOWER_POOL}
        />
      </defs>
      {["back", "upper", "lower"].map((paint) => (
        <rect key={paint} {...box} fill={`url(#${id}-${paint})`} />
      ))}
      <Fan id={`${id}-left`} bands={left} edge={x} bar={barFrom} part={waist.left.part} pointed={pointed} />
      <Fan id={`${id}-right`} bands={right} edge={end} bar={barTo} part={waist.right.part} pointed={pointed} />
      <path className="fan-edge" fill={`url(#${id}-shade)`} d={waist.left.whole + waist.right.whole} />
      <rect x={barFrom - 1} y={barTop} width={barTo - barFrom + 2} height={BAR} fill={`url(#${id}-bar)`} />
      <rect className="rim" {...box} stroke={`url(#${id}-rim)`} />
      <text className="map-title" x={centre} y={barTop - 7.5 - textGap}>
        Gateway
      </text>
      <text className="map-number" fontSize={numberSize} x={centre} y={barTop + 23.5 + textGap}>
        {count}
      </text>
      <text x={centre} y={barTop + 38.5 + textGap}>
        {requests === 1 ? "request" : "requests"}
      </text>
    </>
  );
}

interface FanProps {
  id: string;
  bands: DrawnBand[];
  edge: number;
  bar: number;
  part: Waist["left"]["part"];
  pointed: string | null;
}

// One side's bands inside the box. All of one colour share a gradient, and a band's threads of one colour a path:
// there can be hundreds of them.
function Fan({ id, bands, edge, bar, part, pointed }: FanProps) {
  const drawn = bands.map((band) => {
    const top = topAtBox(band, edge);
    const paths = new Map<string, string>();
    for (const strip of band.threads ?? [{ colour: band.colour, top: 0, height: band.shape.height }]) {
      paths.set(strip.colour, (paths.get(strip.colour) ?? "") + part(top + strip.top, strip.height));
    }
    return { row: band.row, paths: [...paths] };
  });
  const colours = new Set(drawn.flatMap(({ paths }) => paths.map(([colour]) => colour)));
  return (
    <>
      <defs>
        {[...colours].map((colour) => (
          <linearGradient
            key={colour}
            id={`${id}-${colour}`}
            className="toned"
            style={toned(colour)}
            gradientUnits="userSpaceOnUse"
            x1={edge}
            y1={0}
            x2={bar}
            y2={0}
          >
            <Stops stops={TO_STEEL} />
          </linearGradient>
        ))}
      </defs>
      {drawn.map(({ row, paths }) => (
        <g key={row} className={`metal ${pointed === row ? "hit" : ""}`}>
          {paths.map(([colour, d]) => (
            <path key={colour} d={d} fill={`url(#${id}-${colour})`} />
          ))}
        </g>
      ))}
    </>
  );
}
