// What dims all bands but the one that's pointed at: a veil in the background's colour over each of them. It lies over
// the drawing and its moving light, so both are dimmed as one, and the light never has to stop.
import { toned } from "../../shared/metal/tones";
import type { Waist } from "./GatewayBox";
import { litParts, lineAt, slice, type DrawnBand } from "./shapes";

interface VeilProps {
  boxId: string; // the gateway box's
  waist: Waist;
  left: DrawnBand[];
  right: DrawnBand[];
  pointed: string | null; // the row whose band stays clear
}

export function Veil({ boxId, waist, left, right, pointed }: VeilProps) {
  const over = (bands: DrawnBand[], inBox: (band: DrawnBand) => string) =>
    bands.map((band) => {
      const { id, row, colour, shape, threads } = band;
      return (
        <g key={id} className={`toned ${pointed === row ? "hit" : ""}`} style={toned(colour)}>
          {/* Half a pixel wider than the band, or its edges would shine through. */}
          <path className="veil" d={slice(shape, -0.5, shape.height + 0.5)} />
          <path className="veil" d={inBox(band)} fill={`url(#${boxId}-back)`} />
          {/* The band's own shine lies under the moving light, so it gets one over it. */}
          <g className="shine over-light">
            {!threads && <path className="brighter" d={litParts(shape).face} />}
            <path className="line" d={lineAt(shape, 1.2)} stroke="#fff" strokeWidth={1.6} />
          </g>
        </g>
      );
    });
  return (
    <svg className="veils" aria-hidden>
      {over(left, waist.left.ofBand)}
      {over(right, waist.right.ofBand)}
    </svg>
  );
}
