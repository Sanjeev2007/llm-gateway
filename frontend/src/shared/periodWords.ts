import { formatDay } from "./formatWhen";
import type { Timeframe } from "./TimeframePicker";

// How each choice is said, and the period just as long before it, which the Live map's tiles compare with. A custom
// one has its dates in the heading, and "this period" beside each number.
const PERIODS = {
  hour: ["last hour", "hour"],
  day: ["last 24 hours", "24 hours"],
  "3-days": ["last 3 days", "3 days"],
  week: ["last 7 days", "7 days"],
  month: ["last 30 days", "30 days"],
  custom: ["this period", "period"],
};

export function periodWords({ timeframe, from, to }: Timeframe) {
  const [period, length] = PERIODS[timeframe];
  const dates = from && to && (from === to ? formatDay(from) : `${formatDay(from)} to ${formatDay(to)}`);
  return { heading: dates || period, period, before: `vs the ${length} before` };
}
