// The usage graphs, in plain SVG: the axes, and a line or columns over them. Pointing at a step shows its numbers.
import { Fragment, useId, useState, type CSSProperties, type ReactNode } from "react";
import { Stops, toned, type Stop } from "../../shared/metal/tones";
import { Bead, Wire, WirePaints } from "../../shared/metal/Wire";
import { useWidth } from "../../shared/useWidth";
import { ColumnPaints, MetalColumn } from "./MetalColumn";

const LEFT = 52; // room for the numbers beside the grid
const NARROWEST = 240; // below this the drawing is scaled down
const NAME_ROOM = 80; // the longest name under a graph, "23 Dec 14:35", and a gap
const MARGIN = 16; // free in the card beside a graph, as usage.css has it
// Under a line alone: a faint sheen of its colour that fades out to the bottom.
const AREA: Stop[] = [
  [0, "var(--c)", 0.22],
  [1, "var(--c)", 0.03],
];

export interface Step {
  axis: string; // its name under the graph
  full: string; // its name in the tooltip
}

type Scale = (value: number) => number;

interface GraphProps {
  label: string; // what the graph shows, for screen readers
  steps: Step[];
  tips: [name: string, value: string][][]; // each step's numbers, as the tooltip says them
  height: number;
  most: number; // the highest value drawn
  sayTick: (value: number, top: number) => string;
}

// The top of the scale: a round number of four equal parts that holds `most`.
function topOf(most: number) {
  // Read from text: in some browsers 10 ** -4 is a hair under 0.0001.
  const size = Number(`1e${Math.floor(Math.log10(most / 4))}`);
  const part = [1, 1.5, 2, 3, 4, 5, 10].find((times) => times * size * 4 >= most)!;
  return part * size * 4;
}

function Graph(props: GraphProps & { children: (x: Scale, y: Scale, width: number) => ReactNode }) {
  const { label, steps, tips, height, most, sayTick, children } = props;
  // Drawn as wide as it is on the screen, so that the letters keep their size.
  const [box, measured] = useWidth();
  const width = Math.max(measured, NARROWEST);
  const [pointed, setPointed] = useState<number>();
  // Another timeframe can have fewer steps than the one that was pointed at.
  const at = pointed !== undefined && pointed < steps.length ? pointed : undefined;
  const top = topOf(most);
  const apart = (width - LEFT - 6) / Math.max(1, steps.length - 1);
  const x = (step: number) => LEFT + step * apart;
  const y = (value: number) => 8 + (height - 8) * (1 - value / top);
  // Four or five names fit under a graph, however many steps it has, and fewer under a narrow one.
  const every = Math.max(1, Math.ceil(steps.length / Math.min(4.5, (width - LEFT) / NAME_ROOM)));
  const isNamed = (step: number) => {
    const after = step % every; // the steps since the last one named
    // The last step is named too when it's far enough behind the one before it.
    const atEnd = step === steps.length - 1 && after > every / 2 && after * apart >= NAME_ROOM;
    // A name is centred under its step, so a long one near the end would stick out of the card. A letter is about
    // 6px wide.
    return (after === 0 || atEnd) && x(step) + 3 * steps[step].axis.length <= width + MARGIN;
  };

  return (
    <div className="usage-graph" ref={box}>
      <svg
        viewBox={`0 0 ${width} ${height + 24}`}
        role="img"
        aria-label={label}
        onPointerLeave={() => setPointed(undefined)}
      >
        {[0, 1, 2, 3, 4].map((line) => (
          <g key={line}>
            <line className="grid" x1={LEFT} x2={width} y1={y((top * line) / 4)} y2={y((top * line) / 4)} />
            {line % 2 === 0 && (
              <text x={LEFT - 8} y={y((top * line) / 4) + 4} textAnchor="end">
                {sayTick((top * line) / 4, top)}
              </text>
            )}
          </g>
        ))}
        {steps.map(
          (step, i) =>
            isNamed(i) && (
              <text key={i} x={x(i)} y={height + 18} textAnchor="middle">
                {step.axis}
              </text>
            )
        )}
        {/* Keyed by what the graph says, so other numbers are drawn, and animated, anew. */}
        <g key={JSON.stringify([steps, tips])}>{children(x, y, width)}</g>
        {at !== undefined && <line className="cross" x1={x(at)} x2={x(at)} y1={8} y2={height} />}
        {/* What's pointed at: the whole height of each step. */}
        {steps.map((_, i) => {
          // Half a step to each side, but not past the grid: a wider area would lie over the menu beside the card.
          const left = Math.max(LEFT, x(i) - apart / 2);
          const right = Math.min(width, x(i) + apart / 2);
          return (
            <rect
              key={i}
              className="step"
              x={left}
              y={0}
              width={right - left}
              height={height}
              onPointerEnter={() => setPointed(i)}
            />
          );
        })}
      </svg>
      {at !== undefined && (
        // Beside the line, on the side that has more room, so that it stays inside the card.
        <div
          className={x(at) > width / 2 ? "tip before" : "tip"}
          style={{ left: `${(x(at) / width) * 100}%` }}
        >
          <b>{steps[at].full}</b>
          {tips[at].map(([name, value]) => (
            <div key={name}>
              <span>{name}</span>
              <b>{value}</b>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export interface Line {
  colour: string; // the name of its CSS variable, like "a1"
  values: (number | null)[]; // null: nothing to say, which breaks the line
}

/** One or two lines. One alone has the area under it filled. */
export function LineGraph({ lines, ...graph }: Omit<GraphProps, "most"> & { lines: Line[]; least: number }) {
  const id = useId();
  const known = lines.flatMap((line) => line.values).filter((value) => value !== null);
  // `least`: the scale of a graph whose values are all 0 or close to it.
  const most = Math.max(graph.least, ...known);

  return (
    <Graph {...graph} most={most}>
      {(x, y) => (
        // One sweep from the first step on, so that every line and gap appears in step with the time axis.
        <g className="sweep" style={{ "--from": `${LEFT}px` } as CSSProperties}>
          {lines.map(({ colour, values }) => (
            <g key={colour} className="toned" style={toned(colour)}>
              <WirePaints id={`${id}${colour}`} period={170} />
              {lines.length === 1 && (
                <linearGradient id={`${id}-area`} x2={0} y2={1}>
                  <Stops stops={AREA} />
                </linearGradient>
              )}
              {unbroken(values).map((run) => {
                const points = run.map(([step, value]) => `${x(step).toFixed(1)},${y(value).toFixed(1)}`).join(" ");
                const [first, value] = run[0];
                const [last] = run[run.length - 1];
                if (run.length === 1) {
                  return <Bead key={first} id={`${id}${colour}`} x={x(first)} y={y(value)} size={4} />;
                }
                return (
                  <Fragment key={first}>
                    {lines.length === 1 && (
                      <polygon
                        fill={`url("#${id}-area")`}
                        points={`${points} ${x(last)},${graph.height} ${x(first)},${graph.height}`}
                      />
                    )}
                    <Wire id={`${id}${colour}`} points={points} thick={3.6} />
                  </Fragment>
                );
              })}
            </g>
          ))}
        </g>
      )}
    </Graph>
  );
}

// The parts of a line between its gaps, each a list of [step, value].
function unbroken(values: (number | null)[]) {
  const runs: [number, number][][] = [[]];
  values.forEach((value, step) => {
    if (value === null) runs.push([]);
    else runs[runs.length - 1].push([step, value]);
  });
  return runs.filter((run) => run.length);
}

interface Column {
  name: string;
  colour: string;
  values: number[];
}

/** Two counts per step, the second on top of the first. */
export function ColumnGraph(props: Omit<GraphProps, "most"> & { columns: Column[] }) {
  const { columns, ...graph } = props;
  const [below, above] = columns;
  const id = useId();
  // At least 4, so that the grid's numbers are whole.
  const most = Math.max(4, ...below.values.map((value, step) => value + above.values[step]));

  return (
    <Graph {...graph} most={most}>
      {(x, y, width) => {
        const wide = Math.min(12, ((width - LEFT) / graph.steps.length) * 0.62);
        const bars = graph.steps.map((_, step) => {
          // At least 2 high, so that one failure beside thousands can be seen.
          const tall = (count: number) => (count ? Math.max(2, y(0) - y(count)) : 0);
          const first = tall(below.values[step]);
          const second = tall(above.values[step]);
          const bar = { x: x(step) - wide / 2, width: wide };
          const at = { "--at": step / Math.max(1, graph.steps.length - 1) } as CSSProperties;
          return (
            <g key={step} className="rise" style={at}>
              {first > 0 && (
                <g className="toned" style={toned(below.colour)}>
                  <MetalColumn {...bar} id={id + below.name} name={below.name} y={graph.height - first} height={first} />
                </g>
              )}
              {/* A gap of 2 between the two. */}
              {second > 0 && (
                <g className="toned" style={toned(above.colour)}>
                  <MetalColumn
                    {...bar}
                    id={id + above.name}
                    name={above.name}
                    y={graph.height - first - second - (first > 0 ? 2 : 0)}
                    height={second}
                  />
                </g>
              )}
            </g>
          );
        });
        return (
          <>
            {columns.map(({ name, colour }) => (
              <g key={name} className="toned" style={toned(colour)}>
                <ColumnPaints id={id + name} wide={wide} />
              </g>
            ))}
            {bars}
          </>
        );
      }}
    </Graph>
  );
}
