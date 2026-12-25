// The usage of the timeframe picked: what the Usage page shows for all apps, and an app's page for one.
import { useCallback, type ReactNode } from "react";
import type { UsageReport } from "../../api";
import { LoadingCards } from "../../shared/LoadingCards";
import { TimeframePicker, isLongerThanADay, isRunning, useTimeframe, type Timeframe } from "../../shared/TimeframePicker";
import { Unreachable } from "../../shared/Unreachable";
import { useList } from "../../shared/useList";
import UsageBreakdown from "./UsageBreakdown";
import UsageGraphs from "./UsageGraphs";
import UsageTiles from "./UsageTiles";
import "./usage.css";

const PERIODS: Record<Timeframe["timeframe"], string> = {
  hour: "in the last hour",
  day: "in 24 hours",
  "3-days": "in 3 days",
  week: "in 7 days",
  month: "in 30 days",
  custom: "in this period",
};

const useUsageTimeframe = () => useTimeframe("month");

/** The timeframe list of these pages, for the top line. */
export function UsagePicker() {
  const [timeframe, setTimeframe] = useUsageTimeframe();
  return <TimeframePicker value={timeframe} onPick={setTimeframe} />;
}

interface UsageOfTimeframeProps<Report> {
  ask: (timeframe: Timeframe) => Promise<Report>; // the same function between drawings
  children?: (report: Report) => ReactNode; // what a page shows of the report besides
}

export default function UsageOfTimeframe<Report extends UsageReport>({ ask, children }: UsageOfTimeframeProps<Report>) {
  const [timeframe] = useUsageTimeframe();
  // The timeframe comes back with its numbers, so the words are always those of the numbers shown.
  const load = useCallback(() => ask(timeframe).then((report) => ({ report, timeframe })), [ask, timeframe]);
  // As for a searched list: another timeframe keeps the numbers until its own are there.
  const { list: page, reload } = useList(load);

  if (page.state === "loading") return <LoadingCards count={2} />;
  if (page.state === "failed") return <Unreachable underTitle onTryAgain={reload} />;
  const { report } = page.data;
  return (
    <>
      {report.total.requests ? (
        <>
          <UsageTiles {...report} running={isRunning(page.data.timeframe)} />
          <UsageGraphs
            report={report}
            period={PERIODS[page.data.timeframe.timeframe]}
            dated={isLongerThanADay(page.data.timeframe)}
          />
          <UsageBreakdown report={report} />
        </>
      ) : (
        <div className="state-box">
          <h2>No usage in this timeframe</h2>
        </div>
      )}
      {children?.(report)}
    </>
  );
}
