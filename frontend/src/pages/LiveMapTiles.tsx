// The Live map's four tiles (v6): three follow the timeframe and compare with the period before, and one is money.
import type { ReactNode } from "react";
import type { LiveMapTiles, Trend } from "../api";
import { formatCount } from "../shared/formatCount";
import { formatMoney } from "../shared/formatMoney";
import { formatTook } from "../shared/requestLooks";
import "../shared/tiles.css";

// The colour of a change and of the small line: for the better, for the worse, or "" for no change to speak of.
type Tone = "good" | "bad" | "";

/**
 * The line under a tile's number: how much more there is than in the period before, rounded as it's shown.
 * `moreIsGood` says which way is for the better. Nothing when there's no period before to compare with.
 */
function compare(by: number | null, moreIsGood: boolean, size: (by: number) => string, before: string) {
  if (by === null) return {};
  const tone: Tone = by === 0 ? "" : by > 0 === moreIsGood ? "good" : "bad";
  const under = (
    <>
      <span className={tone}>
        {by !== 0 && (
          // The arrow says which way, so that the colour isn't the only sign.
          <span role="img" aria-label={by > 0 ? "up" : "down"}>
            {by > 0 ? "▲ " : "▼ "}
          </span>
        )}
        {size(Math.abs(by))}
      </span>{" "}
      {before}
    </>
  );
  return { tone, under };
}

// Two digits are enough under 100, and a month's few requests a minute still don't show as 0.
function perMinute(value: number) {
  return value.toLocaleString("en-US", value < 100 ? { maximumSignificantDigits: 2 } : { maximumFractionDigits: 0 });
}

// Cut, not rounded. The tiny addition keeps 29 of 100, which computes as 28.999…, from being cut to 28.
function cut(number: number) {
  return Math.floor(number + 1e-6);
}

// Cut, so that one failure in thousands doesn't show as 100%.
function percent(share: number) {
  return `${(cut(share * 1000) / 10).toFixed(1)}%`;
}

function spentOfBudget({ amount, budget }: LiveMapTiles["spent"]) {
  if (Number(budget) === 0) return "no monthly budget";
  const share = (Number(amount) / Number(budget)) * 100;
  return `${share > 0 && share < 1 ? "<1" : cut(share)}% of ${formatMoney(budget)} budget`;
}

export function Tiles({ tiles, before }: { tiles: LiveMapTiles; before: string }) {
  const { requests_per_minute: rate, answered, reply_time: replyTime, spent } = tiles;

  return (
    <div className="tiles-box">
      <div className="tiles">
        <Tile
          label="Requests per minute"
          value={rate && perMinute(rate.value)}
          trend={rate?.trend}
          {...(rate &&
            compare(
              rate.before === null ? null : Math.round((rate.value / rate.before - 1) * 100),
              true,
              (percent) => `${formatCount(percent)}%`,
              before
            ))}
        />
        <Tile
          label="Answered"
          value={answered && percent(answered.value)}
          trend={answered?.trend}
          {...(answered &&
            compare(
              answered.before === null ? null : Math.round((answered.value - answered.before) * 1000) / 10,
              true,
              (points) => `${points.toFixed(1)} pts`,
              before
            ))}
          note={
            answered &&
            `refused ${formatCount(answered.refused)} · failed ${formatCount(answered.failed)}`
          }
        />
        <Tile
          label="Reply time, p95"
          value={replyTime && formatTook(replyTime.p95_ms)}
          trend={replyTime?.trend}
          {...(replyTime &&
            compare(
              replyTime.before_p95_ms === null
                ? null
                : Math.round((replyTime.p95_ms - replyTime.before_p95_ms) / 100) / 10,
              false,
              (seconds) => `${seconds.toFixed(1)} s`,
              before
            ))}
          note={replyTime && `median ${formatTook(replyTime.median_ms)}`}
        />
        <Tile label="Spent this month" value={formatMoney(spent.amount)} under={spentOfBudget(spent)} />
      </div>
    </div>
  );
}

interface TileProps {
  label: string;
  value: string | null; // null: nothing to say in this timeframe
  trend?: Trend;
  tone?: Tone;
  under?: ReactNode;
  note?: string | null;
}

// Each line keeps its place when it has nothing to say, so that no tile changes its height.
function Tile({ label, value, trend, tone = "", under, note }: TileProps) {
  return (
    <div className="card tile">
      <div className="tile-label">{label}</div>
      <div className="tile-main">
        <b className="figure">{value ?? "–"}</b>
        {trend && value !== null && <SmallLine values={trend} tone={tone} />}
      </div>
      <div className="tile-under">{under}</div>
      <div className="tile-note">{note}</div>
    </div>
  );
}

const LINE = { width: 96, height: 28 };

// v6's small line. A part with nothing to say has no point, and the line goes on to the next one.
function SmallLine({ values, tone }: { values: Trend; tone: Tone }) {
  const known = values.filter((value) => value !== null);
  const least = Math.min(...known);
  const range = Math.max(...known) - least || 1;
  const points = values.flatMap((value, i) => {
    if (value === null) return [];
    const x = (i * (LINE.width - 4)) / (values.length - 1) + 2;
    const y = LINE.height - 3 - ((value - least) / range) * (LINE.height - 6);
    return [[x.toFixed(1), y.toFixed(1)]];
  });
  const last = points.at(-1);

  return (
    <svg className={`small-line ${tone}`} width={LINE.width} height={LINE.height} aria-hidden="true">
      <polyline points={points.map((point) => point.join(",")).join(" ")} />
      {last && <circle cx={last[0]} cy={last[1]} r="2.5" />}
    </svg>
  );
}
