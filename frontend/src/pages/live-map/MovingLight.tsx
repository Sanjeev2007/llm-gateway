// The light that flows along the Live map's bands. The drawing itself never changes: long strips with a repeating
// pattern of tones lie over it, each cut to the shape of the bands it belongs to, and slowly slide to the right behind
// that cut. Only their transform moves, which costs the browser far less than painting the bands again.
import { useSyncExternalStore, type CSSProperties } from "react";
import { horizonOf } from "./ChromeBand";
import { BOX_WIDTH, type Waist } from "./GatewayBox";
import { buildOf, HEIGHT, litParts, slice, type DrawnBand } from "./shapes";
import { DARKEST, DEEP, HOT, LIT, RICH, toned } from "../../shared/metal/tones";

const SPEED = 7; // pixels a second
// How many times a second the light moves on. It then goes 0.7 of a pixel, which isn't seen as a step.
const MOVES = 10;
const GLINT_SPEED = 72; // pixels a second, for the light along the band that's pointed at

const PLATE_LEAN = -28.8; // degrees, as the streak on a plate
const LEAN = -9;

type Tone = [at: number, tone: string]; // `at`: a part of the pattern's length

const white = (opacity: number | string) => `rgb(255 255 255 / ${opacity})`;
const black = (opacity: number) => `rgb(0 0 0 / ${opacity})`;
const whitish = (part: number) => `color-mix(in srgb, #fff ${part * 100}%, ${DEEP})`;

// The patterns carry the tones ChromeBand gives the same parts, and end as they start, so that no seam shows.
const FACE: Tone[] = [
  [0, DEEP],
  [0.07, RICH],
  [0.2, HOT],
  [0.25, LIT],
  [0.32, DEEP],
  [0.4, DARKEST],
  [0.5, DEEP],
  [0.64, LIT],
  [0.7, HOT],
  [0.74, RICH],
  [0.83, DARKEST],
  [1, DEEP],
];
const PLATE: Tone[] = [
  [0, DEEP],
  [0.09, LIT],
  [0.2, HOT],
  [0.23, "#fff"],
  [0.255, HOT],
  [0.285, LIT],
  [0.375, DEEP],
  [0.5, DARKEST],
  [0.62, DEEP],
  [0.74, LIT],
  [0.84, RICH],
  [1, DEEP],
];
const BEVEL: Tone[] = [
  [0, LIT],
  [0.1, DEEP],
  [0.25, DARKEST],
  [0.4, LIT],
  [0.47, HOT],
  [0.58, DEEP],
  [0.7, DARKEST],
  [0.86, LIT],
  [1, LIT],
];
const LINE: Tone[] = [
  [0, whitish(0.55)],
  [0.12, whitish(0.95)],
  [0.26, whitish(1)],
  [0.38, whitish(0.35)],
  [0.54, whitish(0.4)],
  [0.66, whitish(1)],
  [0.78, whitish(0.95)],
  [0.9, whitish(0.3)],
  [1, whitish(0.55)],
];
const softly = (opacity: number): Tone[] => [
  [0, white(0)],
  [0.3, white(opacity)],
  [0.6, white(0)],
  [1, white(0)],
];
const STEEL: Tone[] = [
  [0, black(0)],
  [0.25, black(0.6)],
  [0.45, black(0.15)],
  [0.55, white("var(--bar-light)")],
  [0.65, white(0.6)],
  [0.85, white(0)],
  [1, black(0)],
];

// How far ahead each colour's pattern is, in pixels, so that not all bands shine in the same place.
const AHEAD: Record<string, number> = { a2: 90, a3: 35, a4: 150, a5: 65, "band-red": 120, "band-ok": 20 };

interface StripProps {
  cut: string; // the shape it's seen through
  colour: string;
  light: string; // a CSS gradient
  lean: number;
  width: number;
  start: number; // where its left edge is at first,
  end: number; // and at last
  animation: CSSProperties;
}

const Strip = ({ cut, colour, light, lean, width, start, end, animation }: StripProps) => (
  <div className="cut" style={{ "--cut": `path("${cut}")` } as CSSProperties}>
    <div
      className="strip toned"
      style={
        {
          ...toned(colour),
          ...animation,
          width,
          "--light": light,
          "--lean": `${lean}deg`,
          "--start": `${start}px`,
          "--end": `${end}px`,
        } as CSSProperties
      }
    />
  </div>
);

// How far a leaning strip sticks out at the top and at the bottom.
const reachOf = (lean: number) => (HEIGHT / 2) * Math.tan((Math.abs(lean) * Math.PI) / 180);

interface FlowProps {
  cut: string;
  from: number; // the cut's left end
  to: number; // and its right one
  pattern: Tone[];
  period: number; // the pattern's length, in pixels
  lean: number;
  colour?: string;
  ahead?: number;
}

// A strip that moves by one period of its pattern, and then stands as it stood before.
function Flow({ cut, from, to, pattern, period, lean, colour = "a1", ahead = AHEAD[colour] ?? 0 }: FlowProps) {
  if (!cut) return null;
  const tones = pattern.map(([at, tone]) => `${tone} ${at * period}px`).join(", ");
  const reach = reachOf(lean);
  // All strips move on at the same moments, 10 times a second. Else there'd be another one to move in nearly every
  // frame, and the browser would put the whole map together again 60 times a second. The 8 milliseconds are half a
  // frame: right on a frame, some strips would move in that one and the others in the next.
  const moves = Math.round((period / SPEED) * MOVES);
  const delay = Math.round((-ahead / SPEED) * MOVES) / MOVES - 0.008;
  return (
    <Strip
      cut={cut}
      colour={colour}
      light={`repeating-linear-gradient(in srgb to right, ${tones})`}
      lean={lean}
      width={to - from + 2 * reach + period}
      start={from - period - reach}
      end={from - reach}
      animation={{
        animationName: "slide",
        animationDuration: `${moves / MOVES}s`,
        animationTimingFunction: `steps(${moves})`,
        animationDelay: `${delay}s`,
        animationIterationCount: "infinite",
      }}
    />
  );
}

// The bands that share their strips: those of one colour, with the plates apart, as their light leans more.
function groupsOf(bands: DrawnBand[]) {
  const groups = new Map<string, DrawnBand[]>();
  for (const band of bands) {
    const key = `${band.colour} ${buildOf(band.shape) === "plate"}`;
    groups.set(key, [...(groups.get(key) ?? []), band]);
  }
  return [...groups].map(([key, group]) => {
    const parts = group.map(({ shape }) => litParts(shape));
    const plate = buildOf(group[0].shape) === "plate";
    return {
      key,
      plate,
      face: parts.map(({ face }) => face).join(""),
      bevels: parts.map(({ bevels }) => bevels).join(""),
      line: parts.map(({ line }) => line).join(""),
      shared: {
        colour: group[0].colour,
        from: Math.min(...group.map(({ shape }) => shape.x1)),
        to: Math.max(...group.map(({ shape }) => shape.x2)),
        lean: plate ? PLATE_LEAN : LEAN,
      },
    };
  });
}

// The dark horizons of these plates once more, over the light that passes behind them.
function Horizons({ bands }: { bands: DrawnBand[] }) {
  const plates = bands.filter(({ shape, threads }) => !threads && buildOf(shape) === "plate");
  if (!plates.length) return null;
  return (
    <svg>
      {plates.map(({ id }) => (
        <use key={id} href={`#${horizonOf(id)}`} />
      ))}
    </svg>
  );
}

const watchPage = (onChange: () => void) => {
  document.addEventListener("visibilitychange", onChange);
  return () => document.removeEventListener("visibilitychange", onChange);
};

interface LightProps {
  bands: DrawnBand[];
  waist: Waist;
  off: boolean; // while one band is pointed at, the others are dimmed and its glint is the only light that moves
}

export function MovingLight({ bands, waist, off }: LightProps) {
  const hidden = useSyncExternalStore(watchPage, () => document.hidden);
  const groups = groupsOf(bands.filter((band) => !band.threads));
  const others = bands.find((band) => band.threads);
  const box = { from: waist.x, to: waist.x + BOX_WIDTH, period: 130, lean: LEAN, ahead: 40 };
  return (
    <div className={`lights flowing ${off ? "off" : ""} ${hidden ? "paused" : ""}`} aria-hidden>
      {groups.map(({ key, face, plate, shared }) => (
        <Flow key={key} cut={face} pattern={plate ? PLATE : FACE} period={plate ? 340 : 260} {...shared} />
      ))}
      <Horizons bands={bands} />
      {groups.map(({ key, bevels, shared }) => (
        <Flow key={key} cut={bevels} pattern={BEVEL} period={260} {...shared} />
      ))}
      {groups.map(({ key, line, shared }) => (
        <Flow key={key} cut={line} pattern={LINE} period={260} {...shared} />
      ))}
      {others && (
        <Flow
          cut={slice(others.shape, 0, others.shape.height)}
          from={others.shape.x1}
          to={others.shape.x2}
          pattern={softly(0.2)}
          period={390}
          lean={-13}
        />
      )}
      <Flow cut={waist.left.whole + waist.right.whole} pattern={softly(0.3)} {...box} />
      <Flow cut={waist.bar} pattern={STEEL} {...box} />
    </div>
  );
}

// A glint is soft in front and has a hot core, and then falls into shade: that turn is what makes it metal. The first
// tones are its back. They're the band's own, as white alone would look grey on the dark.
const tone = (light: number, colour: number, opacity: number) =>
  `oklch(from var(--c) ${light} calc(c * ${colour}) h / ${opacity})`;
const FACE_GLINT = `linear-gradient(to right, ${tone(0.3, 0.9, 0)}, ${tone(0.3, 0.9, 0.7)} 24%,
  ${tone(0.42, 0.9, 0.6)} 35%, ${tone(0.72, 1, 0.9)} 42%, ${tone(0.93, 0.4, 1)} 48%, #fff 51%,
  ${tone(0.92, 0.42, 0.95)} 56%, ${tone(0.72, 1, 0.7)} 68%, ${tone(0.7, 1, 0)})`;
const EDGE_GLINT = `linear-gradient(to right, ${tone(0.7, 1, 0)}, ${tone(0.72, 1, 0.6)} 25%,
  ${tone(0.92, 0.42, 0.95)} 44%, #fff 54%, ${tone(0.92, 0.42, 0.9)} 62%, ${tone(0.72, 1, 0.5)} 78%, ${tone(0.7, 1, 0)})`;
const THREADS_GLINT = `linear-gradient(to right, ${white(0)}, ${white(0.4)} 50%, ${white(0)})`;

/** One light that runs along a band once, when it's pointed at. */
export function Glint({ band }: { band: DrawnBand }) {
  const { shape, colour, threads } = band;
  const { x1, x2, y1, height } = shape;
  const plate = !threads && buildOf(shape) === "plate";
  const lean = plate ? PLATE_LEAN : -14;
  const run = (cut: string, light: string, width: number, at: number) => {
    const reach = reachOf(lean);
    const start = x1 - width - reach;
    const end = x2 + reach;
    // The strip's middle is this far from the band's upper left end, where the light arrives after `at` seconds.
    const away = x1 - start - width / 2 - (HEIGHT / 2 - y1) * (reach / (HEIGHT / 2));
    return (
      <Strip
        cut={cut}
        colour={colour}
        light={light}
        lean={lean}
        width={width}
        start={start}
        end={end}
        animation={{
          animationName: "slide",
          animationDuration: `${(end - start) / GLINT_SPEED}s`,
          animationTimingFunction: "linear",
          animationDelay: `${at - away / GLINT_SPEED}s`,
          animationFillMode: "both",
        }}
      />
    );
  };
  const { face, bevels, line } = litParts(shape);
  return (
    <div className="lights" aria-hidden>
      {threads ? (
        run(slice(shape, 0, height), THREADS_GLINT, 150, 0.4)
      ) : (
        <>
          {run(face, FACE_GLINT, 130, 0.6)}
          <Horizons bands={[band]} />
          {run(bevels + line, EDGE_GLINT, 90, 0.4)}
        </>
      )}
    </div>
  );
}
