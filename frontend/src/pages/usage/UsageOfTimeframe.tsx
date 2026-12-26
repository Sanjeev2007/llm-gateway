// The lists for the timeframe and the provider, and the usage of what's picked: what the Usage page shows for all apps, and an app's page for one.
import { useCallback, type ReactNode } from "react";
import type { Provider, UsageReport } from "../../api";
import { LoadingCards } from "../../shared/LoadingCards";
import { periodWords } from "../../shared/periodWords";
import { NotCounted, ProviderPicker } from "../../shared/ProviderPicker";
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

/** The timeframe of these pages, 30 days unless another was picked. All apps' pages share one. */
export const useUsageTimeframe = (page: "usage" | "app usage") => useTimeframe(page, "month");

interface UsageOfTimeframeProps<Report> {
  page: string; // who remembers what's picked on the big graph
  timeframe: Timeframe;
  onPick: (timeframe: Timeframe) => void;
  provider?: Provider; // none: all of them
  onPickProvider: (provider?: Provider) => void;
  ask: (timeframe: Timeframe, provider?: Provider) => Promise<Report>; // the same function between drawings
  // What a page shows of the report besides, with the picks that the report is of: not yet the ones just picked.
  children?: (report: Report, shown: { timeframe: Timeframe; provider?: Provider }) => ReactNode;
}

export default function UsageOfTimeframe<Report extends UsageReport>(props: UsageOfTimeframeProps<Report>) {
  const { page: name, timeframe, onPick, provider, onPickProvider, ask, children } = props;
  // The picks come back with their numbers, so the words are always those of the numbers shown.
  const load = useCallback(
    () => ask(timeframe, provider).then((report) => ({ report, timeframe, provider })),
    [ask, timeframe, provider]
  );
  // As for a searched list: another pick keeps the numbers until its own are there.
  const { list: page, reload } = useList(load);

  function numbers() {
    if (page.state === "loading") return <LoadingCards count={2} />;
    if (page.state === "failed") return <Unreachable underTitle onTryAgain={reload} />;
    const { report } = page.data;
    return (
      <>
        {page.data.provider && <NotCounted />}
        {report.total.requests ? (
          <>
            <UsageTiles
              {...report}
              running={isRunning(page.data.timeframe)}
              beforeWords={periodWords(page.data.timeframe).before}
            />
            <UsageGraphs
              page={name}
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
        {children?.(report, { timeframe: page.data.timeframe, provider: page.data.provider })}
      </>
    );
  }

  return (
    <>
      {/* Always the first row, so it stays where it is, with what's typed in it, whatever is under it. */}
      <div className="page-picks">
        <TimeframePicker value={timeframe} onPick={onPick} />
        <ProviderPicker value={provider} onPick={onPickProvider} />
      </div>
      {numbers()}
    </>
  );
}
