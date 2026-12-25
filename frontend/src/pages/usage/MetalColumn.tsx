// The metal of a graph's columns: the Live map's thin bands stood upright. The light falls across each column, with hard
// turns, and one slanted light over the whole graph makes it differ a little along their height.
import { DARKEST, DEEP, HOT, LIT, RICH, Stops, type Stop } from "../../shared/metal/tones";

const EDGE = "var(--edge)";
const GLINT = "var(--glint)"; // the crisp line
// In pixels: the bevel and its cut on the left, and the crisp line and the outline on the right.
const BEVEL = 2.2;
const CRISP = 1.8;
const THIN = 6; // a narrower column has no room for them

// Across a column of this many pixels, from its left side. Its lit edge is on the right, where the page's light is.
function across(wide: number): Stop[] {
  const px = (left: number) => left / wide;
  if (wide < THIN) {
    return [
      [0, DEEP],
      [0.3, RICH],
      [0.6, LIT],
      [0.6, HOT],
      [1 - px(0.8), HOT],
      [1 - px(0.8), EDGE],
    ];
  }
  return [
    [px(0.5), EDGE],
    [px(0.5), LIT],
    [px(1.6), RICH],
    [px(1.6), DARKEST],
    [px(BEVEL), DARKEST],
    [px(BEVEL), RICH],
    [0.55, DEEP],
    [0.6, LIT],
    [1 - px(CRISP), LIT],
    [1 - px(CRISP), GLINT],
    [1 - px(0.8), GLINT],
    [1 - px(0.8), EDGE],
  ];
}

const ALONG: Stop[] = [
  [0, DARKEST, 0.3],
  [0.3, DARKEST, 0],
  [0.3, HOT, 0],
  [0.5, HOT, 0.6],
  [0.6, HOT, 0],
  [0.6, DARKEST, 0],
  [0.8, DARKEST, 0.5],
  [1, DARKEST, 0.3],
];

/** The two paints of the columns with this id, inside an element with a colour. */
export const ColumnPaints = ({ id, wide }: { id: string; wide: number }) => (
  <defs>
    <linearGradient id={`${id}-across`}>
      <Stops stops={across(wide)} />
    </linearGradient>
    <linearGradient id={`${id}-along`} gradientUnits="userSpaceOnUse" x1={0} y1={-20} x2={3} y2={60} spreadMethod="repeat">
      <Stops stops={ALONG} />
    </linearGradient>
  </defs>
);

interface MetalColumnProps {
  id: string; // its paints'
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

export function MetalColumn({ id, name, ...place }: MetalColumnProps) {
  // On a thin column the light lies over all of it, so it's weaker: else the colour would go pale.
  const [bevel, crisp, strength] = place.width < THIN ? [0, 0, 0.45] : [BEVEL, CRISP, 1];
  return (
    <>
      <rect className={name} {...place} rx={1} fill={`url("#${id}-across")`} />
      {/* Only over the face, so that the bevel and the crisp line stay as they are. */}
      <rect
        {...place}
        x={place.x + bevel}
        width={place.width - bevel - crisp}
        fill={`url("#${id}-along")`}
        opacity={strength}
      />
    </>
  );
}
