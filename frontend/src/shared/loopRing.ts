// Draws the light of LoopLight.tsx: a thin ring cut out by clip-path, with one strip a side. In each strip a
// picture of the light (a bright head, a long tail) slides by `transform` only, so nothing is painted again, and
// the speed is the same on all four sides. Safari is why it isn't simpler: offset-path stops on screen there,
// animated SVG dashes load its GPU, and a turning conic gradient races along a wide row.

/** Where the middle of the line goes, inside the element the light is put in, and its four corners. */
export interface Outline {
  x: number;
  y: number;
  w: number;
  h: number;
  radii: number[]; // top left, top right, bottom right, bottom left
}

const WIDTH = 1.5; // of the line
const TAIL = 0.35; // the tail's share of the way from one light to the next
const LEAD = 8; // px the light fades over in front of its head
const STRIP = 5; // px, a side strip's depth: enough to hold the line

// A rounded rectangle as an SVG path, clockwise from its top left.
function rounded(x: number, y: number, w: number, h: number, [tl, tr, br, bl]: number[]) {
  const arc = (r: number, toX: number, toY: number) => `A${r} ${r} 0 0 1 ${toX} ${toY}`;
  return (
    `M${x + tl} ${y}H${x + w - tr}${arc(tr, x + w, y + tr)}V${y + h - br}${arc(br, x + w - br, y + h)}` +
    `H${x + bl}${arc(bl, x, y + h - bl)}V${y + tl}${arc(tl, x + tl, y)}Z`
  );
}

// The light along a strip, repeated every `every` px: the tail rising to the head, the short lead, then nothing.
function comet(every: number) {
  const tail = every * TAIL;
  const at = (share: number, px: number) =>
    `color-mix(in srgb, var(--loop) ${Math.round(share * 100)}%, transparent) ${px.toFixed(1)}px`;
  const rise = Array.from({ length: 7 }, (_, step) => at((step / 6) ** 1.35, (tail * step) / 6));
  return `repeating-linear-gradient(to right, ${rise}, ${at(0.35, tail + LEAD / 2)}, ${at(0, tail + LEAD)}, ${at(0, every)})`;
}

/** Draws the light into `ring`, at `speed` px a second, with one light for about every `apart` px of the outline. */
export function drawRing(ring: HTMLElement, { x, y, w, h, radii }: Outline, speed: number, apart: number) {
  const half = WIDTH / 2;
  const width = w + WIDTH;
  const height = h + WIDTH;
  const outer = radii.map((r) => r + half);
  const inner = radii.map((r) => r - half);
  const hole = rounded(WIDTH, WIDTH, width - 2 * WIDTH, height - 2 * WIDTH, inner);
  ring.style.cssText =
    `left:${x - half}px;top:${y - half}px;width:${width}px;height:${height}px;` +
    `clip-path:path(evenodd,"${rounded(0, 0, width, height, outer)}${hole}")`;
  ring.replaceChildren();

  const [tl, tr, br, bl] = outer;
  const around = 2 * (width + height) - tl - tr - br - bl; // a corner counts as its radius, as the strips see it
  const every = around / Math.max(1, Math.round(around / apart));
  // The four sides: its length as the light runs it, its strip's depth (top and bottom hold the corners), where
  // the strip starts, and how it's turned so that its picture runs "forward".
  const sides = [
    [width, tr, 0, 0, 0],
    [height - tr - br, STRIP, width, tr, 90],
    [width, br, width, height, 180],
    [height - tl - bl, STRIP, 0, height - bl, 270],
  ];
  let from = 0; // how far along the outline this side starts
  for (const [length, depth, left, top, turn] of sides) {
    const side = ring.appendChild(document.createElement("i"));
    const slide = side.appendChild(document.createElement("b"));
    const over = turn % 180 ? 0.25 : 0; // the short sides reach into their neighbours, or a gap shows at the joint
    side.style.cssText =
      `left:${left}px;top:${turn === 90 ? top - over : top + over}px;width:${length + 2 * over}px;` +
      `height:${depth}px;transform:rotate(${turn}deg)`;
    slide.style.cssText =
      `left:${-every - ((from - over + every * TAIL) % every)}px;width:${length + 2 * every + 1}px;` +
      `background:${comet(every)}`;
    const run = slide.animate(
      { transform: ["translateX(0)", `translateX(${every}px)`] },
      { duration: (every / speed) * 1000, iterations: Infinity }
    );
    // All strips count from the same moment: they stay in step, and a light drawn again goes on where it was.
    run.startTime = 0;
    from += length;
  }
}
