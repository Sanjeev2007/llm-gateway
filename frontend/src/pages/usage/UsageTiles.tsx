// The five tiles over the graphs, each with its small line.
import type { ReactNode } from "react";
import type { PriceList, UsageReport, UsageStep, UsageTotals } from "../../api";
import { formatCount } from "../../shared/formatCount";
import { costLabel, formatCost } from "../../shared/formatMoney";
import { formatTook } from "../../shared/requestLooks";
import { SmallLine } from "../../shared/SmallLine";
import "../../shared/tiles.css";
import { LOOKS, answeredShare, costOf, formatAnswered, formatUsageCost, tokensOf } from "./usageWords";

// `running`: the timeframe goes on up to now.
export default function UsageTiles({ total, series, price_list, running }: UsageReport & { running: boolean }) {
  // The last step of a running timeframe isn't over yet, so it would always seem to drop.
  const past = running && series.length > 1 ? series.slice(0, -1) : series;
  const lineOf = (value: (step: UsageStep) => number | null) => past.map(value);

  return (
    <div className="usage-tiles">
      <Tile
        label={costLabel(price_list)}
        value={formatUsageCost(costOf(total, price_list))}
        note={price_list === "demo" ? `real ${formatUsageCost(total.real_cost)}` : undefined}
        line={lineOf((step) => Number(costOf(step, price_list)))}
      />
      <Tile
        label="Tokens"
        value={formatCount(tokensOf(total))}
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
        note={`${averageCost(total, price_list)} each on average`}
        line={lineOf((step) => step.requests)}
      />
      <Tile
        label="Answered"
        value={formatAnswered(total)}
        note={`${formatCount(total.refused)} refused · ${formatCount(total.failed)} failed`}
        line={lineOf(answeredShare)}
      />
      <Tile
        label="Reply time, p95"
        value={formatTook(total.p95_ms)}
        note={total.median_ms === null ? undefined : `median ${formatTook(total.median_ms)}`}
        line={lineOf((step) => step.p95_ms)}
      />
    </div>
  );
}

// Only for a report with requests in it.
const averageCost = (total: UsageTotals, priceList: PriceList) =>
  formatCost(String(Number(costOf(total, priceList)) / total.requests));

function Tile({ label, value, note, line }: { label: string; value: string; note?: ReactNode; line: (number | null)[] }) {
  return (
    <div className="card tile">
      <div className="label">{label}</div>
      <b className="figure">{value}</b>
      <div className="note">{note}</div>
      <SmallLine values={line} colour={LOOKS.main} stretch />
    </div>
  );
}
