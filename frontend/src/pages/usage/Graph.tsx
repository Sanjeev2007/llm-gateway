// The usage graphs, in plain SVG: the axes, and a line or columns over them. Pointing at a step shows its numbers.
import { useId, useState, type CSSProperties, type ReactNode } from "react";
import { useWidth } from "../../shared/useWidth";

const LEFT = 52; // room for the numbers beside the grid
const NARROWEST = 240; // below this the drawing is scaled down
const NAME_ROOM = 80; // the longest name under a graph, "23 Dec 14:35", and a gap
const MARGIN = 16; // free in the card beside a graph, as usage.css has it
// A column's colour across it, as [where, how strong], so that it looks like a tube.
const SHEEN = [
  [0, 0.85],
  [0.3, 1],
  [0.72, 0.52],
  [1, 0.85],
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
  const size = 10 ** Math.floor(Math.log10(most / 4));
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
  tone: string; // its colour's class
  values: (number | null)[]; // null: nothing to say, which breaks the line
}

/** One or two lines. One alone has the area under it filled. */
export function LineGraph({ lines, ...graph }: Omit<GraphProps, "most"> & { lines: Line[]; least: number }) {
  const known = lines.flatMap((line) => line.values).filter((value) => value !== null);
  // `least`: the scale of a graph whose values are all 0 or close to it.
  const most = Math.max(graph.least, ...known);

  return (
    <Graph {...graph} most={most}>
      {(x, y) => (
        // One sweep from the first step on, so that every line and gap appears in step with the time axis.
        <g className="sweep" style={{ "--from": `${LEFT}px` } as CSSProperties}>
          {lines.map((line) =>
            unbroken(line.values).map((run) => {
              const points = run.map(([step, value]) => `${x(step).toFixed(1)} ${y(value).toFixed(1)}`).join("L");
              const [first] = run[0];
              const [last] = run[run.length - 1];
              if (run.length === 1) {
                return (
                  <circle key={`${line.tone} ${first}`} className={line.tone} cx={x(first)} cy={y(run[0][1])} r="4" />
                );
              }
              return (
                <g key={`${line.tone} ${first}`} className={line.tone}>
                  {lines.length === 1 && (
                    <path className="area" d={`M${points}L${x(last)} ${graph.height}L${x(first)} ${graph.height}Z`} />
                  )}
                  <path className="cast" d={`M${points}`} transform="translate(-2 3)" />
                  <path className="line" d={`M${points}`} />
                </g>
              );
            })
          )}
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

/** Two counts per step, the second on top of the first. */
export function ColumnGraph(props: Omit<GraphProps, "most"> & { columns: { tone: string; values: number[] }[] }) {
  const { columns, ...graph } = props;
  const [below, above] = columns;
  // One gradient a colour, so that Safari shows the sheen too: it ignores a CSS mask on SVG.
  const id = useId();
  const fill = (tone: string) => ({ fill: `url("#${id}${tone}")` });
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
          const bar = { x: x(step) - wide / 2, width: wide, rx: 2 };
          const at = { "--at": step / Math.max(1, graph.steps.length - 1) } as CSSProperties;
          return (
            <g key={step} className="rise" style={at}>
              {first > 0 && (
                <rect
                  {...bar}
                  className={below.tone}
                  style={fill(below.tone)}
                  y={graph.height - first}
                  height={first}
                />
              )}
              {/* A gap of 2 between the two. */}
              {second > 0 && (
                <rect
                  {...bar}
                  className={above.tone}
                  style={fill(above.tone)}
                  y={graph.height - first - second - (first > 0 ? 2 : 0)}
                  height={second}
                />
              )}
            </g>
          );
        });
        return (
          <>
            <defs>
              {columns.map(({ tone }) => (
                <linearGradient key={tone} id={`${id}${tone}`} className={tone}>
                  {SHEEN.map(([offset, opacity]) => (
                    <stop key={offset} offset={offset} stopOpacity={opacity} />
                  ))}
                </linearGradient>
              ))}
            </defs>
            {bars}
          </>
        );
      }}
    </Graph>
  );
}
