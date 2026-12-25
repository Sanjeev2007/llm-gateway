// The tones of polished metal, all made from one colour. metal.css works them out for everything with the class "toned".
import type { CSSProperties } from "react";
import "./metal.css";

// From nearly black to nearly white.
export const DARKEST = "var(--t0)";
export const DEEP = "var(--t1)";
export const RICH = "var(--t2)";
export const LIT = "var(--t3)";
export const HOT = "var(--t4)";

// How much of its colour a dark tone keeps. With more, amber, teal and green turn brown or grass green.
const KEPT: Record<string, number> = { a2: 0.58, a3: 0.58, "band-ok": 0.58 };

/** The style that gives an element with the class "toned" its tones. */
export const toned = (colour: string) => ({ "--c": `var(--${colour})`, "--k": KEPT[colour] ?? 0.9 }) as CSSProperties;

export type Stop = [at: number, tone: string, opacity?: number];

export const Stops = ({ stops }: { stops: Stop[] }) =>
  stops.map(([at, tone, opacity], i) => (
    <stop key={i} offset={Math.min(1, Math.max(0, at))} style={{ stopColor: tone }} stopOpacity={opacity} />
  ));

interface PoolProps {
  id: string;
  at: [x: number, y: number];
  size: [wide: number, high: number]; // from its middle to its edge
  turn: number; // degrees
  stops: Stop[];
}

/** A soft, tilted spot of light. */
export const Pool = ({ id, at, size, turn, stops }: PoolProps) => (
  <radialGradient
    id={id}
    gradientUnits="userSpaceOnUse"
    cx={0}
    cy={0}
    r={1}
    gradientTransform={`translate(${at.join(" ")}) rotate(${turn}) scale(${size.join(" ")})`}
  >
    <Stops stops={stops} />
  </radialGradient>
);
