// A bright dot for each new request: from its app along its band, through the gateway, to the provider that answered.
// The browser moves it by itself, with transform and opacity only, so React draws it once.
import { useEffect, useRef } from "react";
import { Link } from "react-router";
import { toned } from "../../shared/metal/tones";

const TRAVEL_MS = 1_500; // about: for a way across the map that goes up or down by a third of its height
const STOP_MS = 300; // at the end of a leg, so that it's seen arriving, or turning red
const TURN_MS = 80;
const CURVE_PARTS = 16;

type Point = [x: number, y: number];

// `way`: the points it passes, from band to band. The next leg goes on from where the one before has ended.
export interface Leg {
  way: Point[];
  isBad: boolean; // red from its end on, until another one's
}

export interface Route {
  code: string; // the request's
  wait: number; // milliseconds
  colour: string;
  rows: string[]; // the keys of the rows it passes
  legs: Leg[];
}

/** From one point to the next as a band runs: level at both ends. */
function curve([x1, y1]: Point, [x2, y2]: Point) {
  return Array.from({ length: CURVE_PARTS }, (_, i): Point => {
    const t = (i + 1) / CURVE_PARTS;
    // The curve of lineAt() in shapes.ts.
    return [x1 + (x2 - x1) * (1.5 * t * (1 - t) + t ** 3), y1 + (y2 - y1) * (3 - 2 * t) * t * t];
  });
}

/** Its way as keyframes, always at the same speed, and when it's red. */
function framesOf(legs: Leg[], msPerPixel: number) {
  let at = 0;
  let last = legs[0].way[0];
  let wasBad = false;
  const moves = [{ at, point: last }];
  const reds = [{ at, isBad: false }];
  for (const { way, isBad } of legs) {
    for (const stop of way) {
      for (const point of curve(last, stop)) {
        at += Math.hypot(point[0] - last[0], point[1] - last[1]) * msPerPixel;
        last = point;
        moves.push({ at, point });
      }
    }
    reds.push({ at, isBad: wasBad }, { at: at + TURN_MS, isBad });
    at += STOP_MS;
    moves.push({ at, point: last });
    wasBad = isBad;
  }
  reds.push({ at, isBad: wasBad });
  return {
    duration: at,
    moves: moves.map(({ at: ms, point: [x, y] }) => ({ offset: ms / at, transform: `translate(${x}px, ${y}px)` })),
    reds: reds.map(({ at: ms, isBad }) => ({ offset: ms / at, opacity: isBad ? 1 : 0 })),
  };
}

interface DotProps extends Route {
  msPerPixel: number;
  onPoint: (isPointedAt: boolean) => void;
  onArrived: () => void;
}

function Dot({ code, wait, colour, legs, msPerPixel, onPoint, onArrived }: DotProps) {
  const dot = useRef<HTMLAnchorElement>(null);
  const red = useRef<HTMLSpanElement>(null);
  const isPointedAt = useRef(false);

  // Once: a dot isn't started again when the map is drawn again.
  useEffect(() => {
    const { duration, moves, reds } = framesOf(legs, msPerPixel);
    const timing = { duration, delay: wait, fill: "both" } as const;
    const animations = [
      dot.current!.animate(moves, timing),
      dot.current!.animate({ opacity: [0, 1, 1, 0], offset: [0, 0.05, 1 - TURN_MS / duration, 1] }, timing),
      red.current!.animate(reds, timing),
    ];
    animations[0].onfinish = onArrived;
    const seen = setTimeout(() => (dot.current!.style.pointerEvents = "auto"), wait);
    return () => {
      clearTimeout(seen);
      animations.forEach((animation) => animation.cancel());
      if (isPointedAt.current) onPoint(false); // what's taken away can't tell that the mouse left it
    };
  }, []);

  function point(pointedAt: boolean) {
    isPointedAt.current = pointedAt;
    // It waits under the mouse, or it couldn't be clicked.
    for (const animation of dot.current!.getAnimations({ subtree: true })) {
      if (pointedAt) animation.pause();
      else animation.play();
    }
    onPoint(pointedAt);
  }

  return (
    <Link
      ref={dot}
      className="dot toned"
      style={toned(colour)}
      to={`/requests/${encodeURIComponent(code)}`}
      title={code}
      // It's gone before the Tab key gets there. The Requests page has the same request for the keyboard.
      tabIndex={-1}
      onPointerEnter={() => point(true)}
      onPointerLeave={() => point(false)}
    >
      <span className="dot-red" ref={red} />
    </Link>
  );
}

interface DotsProps {
  routes: Route[];
  across: number; // from where the apps' bands begin to where the providers' end, in pixels
  height: number;
  onPoint: (route: Route | null) => void; // the one under the mouse
  onArrived: (code: string) => void;
}

export function Dots({ routes, across, height, onPoint, onArrived }: DotsProps) {
  return (
    <div className="dots">
      {routes.map((route) => (
        <Dot
          key={route.code}
          {...route}
          msPerPixel={TRAVEL_MS / (across + height / 3)}
          onPoint={(isPointedAt) => onPoint(isPointedAt ? route : null)}
          onArrived={() => onArrived(route.code)}
        />
      ))}
    </div>
  );
}
