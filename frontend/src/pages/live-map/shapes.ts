// The shapes of the Live map's bands, as SVG paths. Both what's drawn and the light that moves over it are cut from them.

export const HEIGHT = 560; // the map's, unless blocked apps join it

// A band's top edge runs from (x1, y1) to (x2, y2).
export interface Shape {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  height: number;
}

// One app's part of the band of all other busy apps, at `top` pixels below that band's top edge.
export interface Thread {
  id: number;
  colour: string;
  top: number;
  height: number;
}

export interface DrawnBand {
  id: string; // unique on the page
  row: string; // the key of the row it belongs to
  colour: string; // the name of its CSS variable, like "a1"
  place: number; // its row's, from the top
  shape: Shape;
  threads?: Thread[];
}

/** The line that runs `down` pixels below a band's top edge. */
export function lineAt({ x1, y1, x2, y2 }: Shape, down: number) {
  const middle = (x1 + x2) / 2;
  return `M${x1} ${y1 + down}C${middle} ${y1 + down} ${middle} ${y2 + down} ${x2} ${y2 + down}`;
}

/** The part of a band between `top` and `bottom` pixels below its top edge. */
export function slice(shape: Shape, top: number, bottom: number) {
  const { x1, y1, x2, y2 } = shape;
  const middle = (x1 + x2) / 2;
  return `${lineAt(shape, top)}V${y2 + bottom}C${middle} ${y2 + bottom} ${middle} ${y1 + bottom} ${x1} ${y1 + bottom}Z`;
}

/** How a band is built: the thinner it is, the fewer parts it has room for. */
export function buildOf({ y1, y2, height }: Shape) {
  if (height < 6.5) return "wire"; // lit above, dark below
  if (height < 11.5) return "bar"; // a face and one dark edge
  // Both have a face between two bevels. A plate's also mirrors a horizon, which would be cut up on a steep band.
  return height > 100 && Math.abs(y2 - y1) < height / 2 ? "plate" : "beam";
}

/** Where a beam's or a plate's bevels and its face are, in pixels below its top edge. */
export function bevelled(shape: Shape) {
  const { height } = shape;
  const plate = buildOf(shape) === "plate";
  const bevel = plate ? 9 : height * 0.16;
  return {
    bevel, // its height
    top: 1.5, // where the upper bevel starts
    face: 1.5 + bevel + (plate ? 5 : 1.1),
    faceEnd: height - bevel - (plate ? 6 : 1.4), // the lower bevel starts 1 below
  };
}

/** The parts of a band that catch the moving light. The dark lines between them are left out, so they stay as drawn. */
export function litParts(shape: Shape) {
  const { height } = shape;
  const part = (top: number, bottom: number) => slice(shape, top, bottom);
  switch (buildOf(shape)) {
    case "wire":
      return { face: part(1.25, height * 0.66), bevels: "", line: part(0.35, 1.25) };
    case "bar":
      return { face: part(2.45, height - 2.6), bevels: part(height - 1.3, height - 0.6), line: part(0.55, 1.65) };
    case "beam": {
      const { bevel, face, faceEnd } = bevelled(shape);
      return {
        face: part(face + 0.5, faceEnd),
        bevels: part(1.8, 1.45 + bevel) + part(faceEnd + 1, height - 1.4),
        line: part(0.6, 1.8),
      };
    }
    case "plate": {
      const { bevel, face, faceEnd } = bevelled(shape);
      return {
        face: part(face + 0.5, faceEnd),
        bevels:
          part(1.8, 4.3) +
          part(5.1, 1.5 + bevel) +
          part(faceEnd + 1, faceEnd + 4.6) +
          part(faceEnd + 5.4, faceEnd + 1 + bevel),
        line: part(0.6, 1.8) + part(bevel + 3.7, bevel + 4.5),
      };
    }
  }
}
