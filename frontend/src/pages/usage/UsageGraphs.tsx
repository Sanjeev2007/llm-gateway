// The three graphs: cost, tokens or requests; what was refused or failed; and the reply times.
import {
  SegmentedControl,
  SegmentedControlIndicator,
  SegmentedControlItem,
} from "@ui-sdk/react/segmented-control";
import type { PriceList, UsageReport, UsageStep, UsageTotals } from "../../api";
import { formatCount } from "../../shared/formatCount";
import { formatCost, formatMoney } from "../../shared/formatMoney";
import { toned } from "../../shared/metal/tones";
import { formatTook } from "../../shared/requestLooks";
import { useKept } from "../../shared/useKept";
import { ColumnGraph, LineGraph, type Step } from "./Graph";
import { LOOKS, PER_STEP, costOf, formatUsageCost, stepName, tokensOf } from "./usageWords";

// What the big graph can show: a step's value, and how a value is said.
const PICKS = {
  Cost: {
    value: (usage: UsageTotals, priceList: PriceList) => Number(costOf(usage, priceList)),
    say: (usage: UsageTotals, priceList: PriceList) => formatUsageCost(costOf(usage, priceList)),
    // Under 10 cents, two decimals would name two grid lines the same.
    tick: (value: number, top: number) =>
      value && top < 0.1 ? formatCost(String(value)) : formatMoney(String(value)),
    least: 0.0004, // so that the grid's numbers are whole ten-thousandths of a dollar
  },
  Tokens: {
    value: (usage: UsageTotals) => tokensOf(usage),
    say: (usage: UsageTotals) => formatCount(tokensOf(usage)),
    tick: formatCount,
    least: 4, // so that the grid's numbers are whole
  },
  Requests: {
    value: (usage: UsageTotals) => usage.requests,
    say: (usage: UsageTotals) => formatCount(usage.requests),
    tick: formatCount,
    least: 4,
  },
};
type Measure = keyof typeof PICKS;

interface GraphsProps {
  report: UsageReport;
  period: string; // the timeframe in words, like "in 30 days"
}

// `page` remembers what was picked on the big graph.
export default function UsageGraphs({ page, report, period, dated }: GraphsProps & { page: string; dated: boolean }) {
  const steps = report.series.map((step) => stepName(report.step, step.starts_at, dated));
  const per = PER_STEP[report.step];

  return (
    <>
      <MainGraph page={page} report={report} period={period} steps={steps} per={per} />
      <div className="usage-two">
        <Unanswered report={report} steps={steps} per={per} />
        <ReplyTimes series={report.series} steps={steps} per={per} />
      </div>
    </>
  );
}

function MainGraph({ page, report, period, steps, per }: GraphsProps & { page: string; steps: Step[]; per: string }) {
  const [picked, setPicked] = useKept<Measure>(`${page} graph`, "Cost");
  const { value, say, tick, least } = PICKS[picked];
  // The gateway's own sum: adding up rounded steps could differ from the tile.
  const sum = `${say(report.total, report.price_list)} ${period}`;

  return (
    <section className="card">
      <div className="card-h">
        <h2>
          {picked} {per}
        </h2>
        <span className="sum">{sum}</span>
        <SegmentedControl
          aria-label="What the graph shows"
          value={picked}
          onValueChange={(next) => setPicked(next as Measure)}
        >
          <SegmentedControlIndicator />
          {Object.keys(PICKS).map((name) => (
            <SegmentedControlItem key={name} value={name}>
              {name}
            </SegmentedControlItem>
          ))}
        </SegmentedControl>
      </div>
      <LineGraph
        label={`${picked} ${per}, ${sum}`}
        steps={steps}
        tips={report.series.map((step) => [[picked, say(step, report.price_list)]])}
        lines={[{ colour: LOOKS.main, values: report.series.map((step) => value(step, report.price_list)) }]}
        height={200}
        least={least}
        sayTick={tick}
      />
    </section>
  );
}

function Unanswered({ report, steps, per }: { report: UsageReport; steps: Step[]; per: string }) {
  const { total, series } = report;
  const [refused, failed] = [formatCount(total.refused), formatCount(total.failed)];

  return (
    <section className="card">
      <div className="card-h">
        <h2>Refused and failed {per}</h2>
        <span className="key toned" style={toned(LOOKS.refused)}>Refused {refused}</span>
        <span className="key toned" style={toned(LOOKS.failed)}>Failed {failed}</span>
      </div>
      <ColumnGraph
        label={`Refused and failed ${per}: ${refused} refused, ${failed} failed`}
        steps={steps}
        tips={series.map((step) => [
          ["Refused", formatCount(step.refused)],
          ["Failed", formatCount(step.failed)],
        ])}
        columns={[
          { name: "refused", colour: LOOKS.refused, values: series.map((step) => step.refused) },
          { name: "failed", colour: LOOKS.failed, values: series.map((step) => step.failed) },
        ]}
        height={130}
        sayTick={formatCount}
      />
    </section>
  );
}

const seconds = (ms: number) => `${(ms / 1000).toFixed(ms % 1000 ? 1 : 0)} s`;

// "from 840 ms to 3.9 s", for screen readers.
function range(values: (number | null)[]) {
  const known = values.filter((value) => value !== null);
  return known.length ? `from ${formatTook(Math.min(...known))} to ${formatTook(Math.max(...known))}` : "none";
}

function ReplyTimes({ series, steps, per }: { series: UsageStep[]; steps: Step[]; per: string }) {
  const p95 = series.map((step) => step.p95_ms);
  const median = series.map((step) => step.median_ms);

  return (
    <section className="card">
      <div className="card-h">
        <h2>Reply time {per}</h2>
        <span className="key toned" style={toned(LOOKS.p95)}>p95</span>
        <span className="key toned" style={toned(LOOKS.main)}>Median</span>
      </div>
      <LineGraph
        label={`Reply time ${per}: p95 ${range(p95)}, median ${range(median)}`}
        steps={steps}
        tips={series.map((step) => [
          ["p95", formatTook(step.p95_ms)],
          ["Median", formatTook(step.median_ms)],
        ])}
        lines={[
          { colour: LOOKS.p95, values: p95 },
          { colour: LOOKS.main, values: median },
        ]}
        height={130}
        least={400}
        sayTick={seconds}
      />
    </section>
  );
}
