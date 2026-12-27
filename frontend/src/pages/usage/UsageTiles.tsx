// The four tiles over the graphs, each with its change from the period before and its small line.
import type { ReactNode } from "react";
import type { PriceList, UsageReport, UsageStep, UsageTotals } from "../../api";
import { compare } from "../../shared/compare";
import { formatCount } from "../../shared/formatCount";
import { costLabel, formatCost } from "../../shared/formatMoney";
import { formatTook } from "../../shared/requestLooks";
import { SmallLine } from "../../shared/SmallLine";
import "../../shared/tiles.css";
import { LOOKS, costOf, formatUsageCost, tokensOf } from "./usageWords";

type UsageTilesProps = UsageReport & {
  running: boolean; // the timeframe goes on up to now
  beforeWords: string; // what the period before is called
};

export default function UsageTiles({ total, before, series, price_list, running, beforeWords }: UsageTilesProps) {
  // How many percent more there is than before. Nothing before, or nothing of it: no comparison, not "+100%".
  const change = (now: number, then: number, moreIsGood: boolean) =>
    compare(
      then ? Math.round((now / then - 1) * 100) : null,
      moreIsGood,
      (percent) => `${formatCount(percent)}%`,
      beforeWords
    ).under;
  const slower =
    before?.p95_ms == null || total.p95_ms === null ? null : Math.round((total.p95_ms - before.p95_ms) / 100) / 10;

  // The last step of a running timeframe isn't over yet, so it would always seem to drop.
  const past = running && series.length > 1 ? series.slice(0, -1) : series;
  const lineOf = (value: (step: UsageStep) => number | null) => past.map(value);

  return (
    <div className="usage-tiles">
      <Tile
        label={costLabel(price_list)}
        value={formatUsageCost(costOf(total, price_list))}
        under={change(Number(costOf(total, price_list)), before ? Number(costOf(before, price_list)) : 0, false)}
        note={price_list === "demo" ? `real ${formatUsageCost(total.real_cost)}` : undefined}
        line={lineOf((step) => Number(costOf(step, price_list)))}
      />
      <Tile
        label="Tokens"
        value={formatCount(tokensOf(total))}
        under={change(tokensOf(total), before ? tokensOf(before) : 0, true)}
        note={
          <span className="in-out">
            <span>
              In <b>{formatCount(total.tokens_in)}</b>
            </span>{" "}
            <span>
              Out <b>{formatCount(total.tokens_out)}</b>
            </span>
          </span>
        }
        line={lineOf(tokensOf)}
      />
      <Tile
        label="Requests"
        value={formatCount(total.requests)}
        under={change(total.requests, before?.requests ?? 0, true)}
        note={`${averageCost(total, price_list)} each on average`}
        line={lineOf((step) => step.requests)}
      />
      <Tile
        label="Reply time, p95"
        value={formatTook(total.p95_ms)}
        under={compare(slower, false, (seconds) => `${seconds.toFixed(1)} s`, beforeWords).under}
        note={total.median_ms === null ? undefined : `median ${formatTook(total.median_ms)}`}
        line={lineOf((step) => step.p95_ms)}
      />
    </div>
  );
}

// Only for a report with requests in it.
const averageCost = (total: UsageTotals, priceList: PriceList) =>
  formatCost(String(Number(costOf(total, priceList)) / total.requests));

interface TileProps {
  label: string;
  value: string;
  under?: ReactNode; // the change from the period before
  note?: ReactNode;
  line: (number | null)[];
}

function Tile({ label, value, under, note, line }: TileProps) {
  return (
    <div className="card tile">
      <div className="label">{label}</div>
      <b className="figure">{value}</b>
      <div className="tile-under">{under}</div>
      <div className="note">{note}</div>
      <SmallLine values={line} colour={LOOKS.main} stretch />
    </div>
  );
}
