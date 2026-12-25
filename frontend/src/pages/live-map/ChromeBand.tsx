// A band of polished chrome, standing still. What shines on it more while it's pointed at has the class "shine".
import type { ReactNode } from "react";
import { bevelled, buildOf, lineAt, slice, type DrawnBand, type Shape } from "./shapes";
import { DARKEST, DEEP, HOT, LIT, Pool, RICH, Stops, toned, type Stop } from "../../shared/metal/tones";

const WHITE = "#fff";

// A gradient along a band. `lean` tilts it, so that the light lies slanted over the band.
function Along({ id, shape, stops, lean = 0 }: { id: string; shape: Shape; stops: Stop[]; lean?: number }) {
  const { x1, y1, x2, y2 } = shape;
  const y = (y1 + y2) / 2;
  return (
    <linearGradient id={id} gradientUnits="userSpaceOnUse" x1={x1} y1={y - lean / 2} x2={x2} y2={y + lean / 2}>
      <Stops stops={stops} />
    </linearGradient>
  );
}

// Where a band's two pools of light are, as parts of its length. They move along from band to band, as one lamp's
// reflection does over a row of bars, with a small difference for each.
const NUDGES = [0, 0.05, -0.03, 0.07, -0.05, 0.02, -0.06];
function poolsOf(place: number) {
  const nudge = NUDGES[place % NUDGES.length];
  const first = 0.17 + nudge + (place % 20) * 0.006;
  return [first, first + 0.5 - nudge * 0.4];
}

// The band's gradients. A bevel is bright where the face is dark: that contrast is what makes it look like metal.
function Paints({ id, shape, place }: DrawnBand) {
  const [p, q] = poolsOf(place);
  const face: Stop[] = [
    [0, DEEP],
    [p - 0.13, RICH],
    [p, HOT],
    [p + 0.05, LIT],
    [p + 0.12, DEEP],
    [p + 0.2, DARKEST],
    [q - 0.2, DEEP],
    [q - 0.06, LIT],
    [q, HOT],
    [q + 0.04, RICH],
    [q + 0.13, DARKEST],
    [1, DEEP],
  ];
  const bevel: Stop[] = [
    [0, LIT],
    [p - 0.1, DEEP],
    [p + 0.05, DARKEST],
    [p + 0.2, LIT],
    [p + 0.27, HOT],
    [q - 0.12, DEEP],
    [q, DARKEST],
    [q + 0.16, LIT],
    [1, RICH],
  ];
  const line: Stop[] = [
    [0, WHITE, 0.55],
    [p - 0.08, WHITE, 0.95],
    [p + 0.06, WHITE, 1],
    [p + 0.18, WHITE, 0.35],
    [q - 0.16, WHITE, 0.4],
    [q - 0.04, WHITE, 1],
    [q + 0.08, WHITE, 0.95],
    [q + 0.2, WHITE, 0.3],
  ];
  // It shines where the other line doesn't.
  const fineLine: Stop[] = [
    [0, WHITE, 0.1],
    [p, WHITE, 0.15],
    [p + 0.2, WHITE, 0.85],
    [p + 0.3, WHITE, 0.7],
    [q, WHITE, 0.1],
    [q + 0.2, WHITE, 0.8],
    [1, WHITE, 0.3],
  ];
  const glow: Stop[] = [
    [p - 0.14, WHITE, 0],
    [p, WHITE, 0.7],
    [p + 0.08, WHITE, 0],
    [q - 0.14, WHITE, 0],
    [q, WHITE, 0.7],
    [q + 0.08, WHITE, 0],
  ];
  return (
    <defs>
      <Along id={`${id}-face`} shape={shape} stops={face} lean={40} />
      <Along id={`${id}-bevel`} shape={shape} stops={bevel} />
      <Along id={`${id}-line`} shape={shape} stops={line} />
      <Along id={`${id}-fine-line`} shape={shape} stops={fineLine} />
      <Along id={`${id}-glow`} shape={shape} stops={glow} lean={40} />
    </defs>
  );
}

export function ChromeBand(band: DrawnBand) {
  const { id, shape } = band;
  const { height } = shape;
  const build = buildOf(shape);
  const fill = (top: number, bottom: number, paint: string) => (
    <path d={slice(shape, top, bottom)} fill={`url(#${id}-${paint})`} />
  );
  const line = (down: number, width: number, paint: string) => (
    <path className="line" d={lineAt(shape, down)} strokeWidth={width} stroke={`url(#${id}-${paint})`} />
  );
  const cut = (down: number, width: number) => (
    <path className="line cut-line" d={lineAt(shape, down)} strokeWidth={width} />
  );
  const shine = (down: number, width: number, more?: ReactNode) => (
    <g className="shine">
      <path className="line" d={lineAt(shape, down)} strokeWidth={width} stroke={WHITE} />
      {more}
    </g>
  );
  const whole = <path className="band edge" d={slice(shape, 0, height)} />;

  if (build === "wire") {
    return (
      <>
        <Paints {...band} />
        <path className="band" d={slice(shape, 0, height)} fill={`url(#${id}-face)`} />
        <path className="edge" d={slice(shape, height * 0.66, height)} />
        {line(0.8, 0.9, "line")}
        {shine(0.8, 1.3, fill(0, height * 0.66, "glow"))}
      </>
    );
  }
  if (build === "bar") {
    const faceEnd = height - 2.6;
    return (
      <>
        <Paints {...band} />
        {whole}
        {fill(0.6, faceEnd, "face")}
        {cut(2.1, 0.7)}
        {fill(faceEnd + 0.7, height - 0.6, "bevel")}
        {line(1.1, 1.1, "line")}
        {line(faceEnd + 1, 0.6, "fine-line")}
        {shine(1.2, 1.6, fill(2.4, faceEnd, "glow"))}
      </>
    );
  }
  const { bevel, top, face, faceEnd } = bevelled(shape);
  return (
    <>
      <Paints {...band} />
      {whole}
      {fill(top, top + bevel, "bevel")}
      {build === "beam" && fill(face, faceEnd, "face")}
      {fill(faceEnd + 1, faceEnd + 1 + bevel, "bevel")}
      {cut(top + bevel + 0.4, 0.9)}
      {cut(faceEnd + 0.5, 1)}
      {build === "plate" && (
        <>
          <PlateFace id={id} shape={shape} top={face} bottom={faceEnd} />
          {/* A groove along each bevel, and a second edge line inside the upper one. */}
          {cut(top + 3.2, 0.8)}
          {line(top + bevel + 2.6, 0.8, "line")}
          {cut(faceEnd + 5, 0.8)}
          {line(faceEnd + bevel + 3, 0.7, "fine-line")}
        </>
      )}
      {line(face + 0.2, 0.6, "fine-line")}
      {line(1.2, 1.2, "line")}
      {line(height - 1, 0.7, "fine-line")}
      {shine(1.2, 1.6, build === "beam" && fill(face, faceEnd, "glow"))}
    </>
  );
}

export const horizonOf = (id: string) => `${id}-horizon`;

// A plate is wide enough to mirror a room: a slanted streak of light above, and pools of light on a dark horizon below.
function PlateFace({ id, shape, top, bottom }: { id: string; shape: Shape; top: number; bottom: number }) {
  const { x1, y1, x2, y2 } = shape;
  const height = bottom - top;
  const middle = { ...shape, y1: y1 + top + height / 2, y2: y2 + top + height / 2 };
  const at = (x: number, y: number): [number, number] => [x1 + (x2 - x1) * x, (y1 + y2) / 2 + top + height * y];
  const fill = (paint: string) => <path d={slice(shape, top, bottom)} fill={`url(#${id}-${paint})`} />;
  const streak: Stop[] = [
    [0, DEEP],
    [0.12, LIT],
    [0.25, HOT],
    [0.29, WHITE],
    [0.32, HOT],
    [0.36, LIT],
    [0.47, DEEP],
    [0.62, DARKEST],
    [0.76, DEEP],
    [0.88, LIT],
    [1, RICH],
  ];
  const glow: Stop[] = [
    [0.05, WHITE, 0],
    [0.29, WHITE, 0.6],
    [0.4, WHITE, 0],
    [0.72, WHITE, 0],
    [0.9, WHITE, 0.3],
    [1, WHITE, 0],
  ];
  const floor: Stop[] = [
    [0, DARKEST],
    [0.92, DARKEST],
    [0.955, DEEP, 0.95],
    [1, LIT, 0],
  ];
  const farPool: Stop[] = [
    [0, HOT, 0.9],
    [0.3, LIT, 0.8],
    [0.65, RICH, 0.6],
    [1, DEEP, 0],
  ];
  const nearPool: Stop[] = [
    [0, HOT],
    [0.3, LIT, 0.9],
    [0.6, RICH, 0.6],
    [1, DEEP, 0],
  ];
  return (
    <>
      <defs>
        <Along id={`${id}-streak`} shape={middle} stops={streak} lean={90} />
        <Along id={`${id}-plate-glow`} shape={middle} stops={glow} lean={90} />
        <Pool id={`${id}-floor`} at={at(0.3, 1.72)} size={[340, height * 1.2]} turn={5} stops={floor} />
        <Pool id={`${id}-far-pool`} at={at(0.75, 0.7)} size={[130, 12]} turn={6} stops={farPool} />
        <Pool id={`${id}-near-pool`} at={at(0.2, 1)} size={[120, 44]} turn={-8} stops={nearPool} />
      </defs>
      {fill("streak")}
      <g className="shine">{fill("plate-glow")}</g>
      {/* The moving light passes behind the horizon, so it's drawn once more over that light. */}
      <g id={horizonOf(id)} className="horizon">
        {fill("floor")}
        {fill("far-pool")}
        {fill("near-pool")}
      </g>
    </>
  );
}

// All the other apps in one band: a flat thread per app, as most are thinner than a pixel, and one light over all.
export function ThreadsBand({ id, shape, threads }: DrawnBand & Required<Pick<DrawnBand, "threads">>) {
  const shade: Stop[] = [
    [0, "#000", 0.5],
    [0.22, "#000", 0],
    [0.45, "#000", 0.68],
    [0.72, "#000", 0],
    [1, "#000", 0.6],
  ];
  const light: Stop[] = [
    [0.08, WHITE, 0],
    [0.22, WHITE, 0.24],
    [0.32, WHITE, 0],
    [0.62, WHITE, 0],
    [0.73, WHITE, 0.22],
    [0.82, WHITE, 0],
  ];
  const line: Stop[] = [
    [0, WHITE, 0.3],
    [0.22, WHITE, 1],
    [0.45, WHITE, 0.2],
    [0.73, WHITE, 1],
    [1, WHITE, 0.3],
  ];
  const whole = slice(shape, 0, shape.height);
  return (
    <>
      <defs>
        <Along id={`${id}-shade`} shape={shape} stops={shade} lean={60} />
        <Along id={`${id}-light`} shape={shape} stops={light} lean={60} />
        <Along id={`${id}-line`} shape={shape} stops={line} />
      </defs>
      {threads.map(({ id: app, colour, top, height }) => (
        <path key={app} className="band thread" style={toned(colour)} d={slice(shape, top, top + height)} />
      ))}
      <path d={whole} fill={`url(#${id}-shade)`} />
      <path d={whole} fill={`url(#${id}-light)`} />
      <path className="line" d={lineAt(shape, 0.8)} stroke={`url(#${id}-line)`} strokeWidth={1} />
    </>
  );
}
