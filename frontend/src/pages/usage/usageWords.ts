// How the usage pages say their numbers.
import type { PriceList, UsageReport, UsageTotals } from "../../api";
import { formatCost, formatMoney } from "../../shared/formatMoney";
import { formatPercent } from "../../shared/formatPercent";
import { formatDay, formatFullTime, formatWhen } from "../../shared/formatWhen";

// The colours of the graphs, bars and legends, as names of CSS variables. `main` is any line on its own, and the median.
export const LOOKS = { main: "a1", p95: "a2", refused: "a4", failed: "band-red", other: "faint" };

export const costOf = (usage: Pick<UsageTotals, "real_cost" | "demo_cost">, priceList: PriceList) =>
  priceList === "demo" ? usage.demo_cost : usage.real_cost;

/** Four decimals, as a request's cost has, and two from $10 on. */
export function formatUsageCost(amount: string) {
  const dollars = Number(amount);
  return dollars > 0 && dollars < 10 ? formatCost(amount) : formatMoney(amount);
}

export const tokensOf = (usage: Pick<UsageTotals, "tokens_in" | "tokens_out">) => usage.tokens_in + usage.tokens_out;

// Requests still running are neither answered nor not answered.
const finishedOf = ({ done, refused, failed }: UsageTotals) => done + refused + failed;

/** From 0 to 1, and null when no request has finished. */
export const answeredShare = (usage: UsageTotals) => (finishedOf(usage) ? usage.done / finishedOf(usage) : null);

/** "98.6%", and "—" when no request has finished. */
export function formatAnswered(usage: UsageTotals) {
  const share = answeredShare(usage);
  return share === null ? "—" : formatPercent(share);
}

export const PER_STEP: Record<UsageReport["step"], string> = {
  "5-minutes": "per 5 minutes",
  hour: "per hour",
  day: "per day",
  month: "per month",
};

/** A step's name on a graph's axis, and in full in its tooltip. `dated`: the steps are of more than one day. */
export function stepName(step: UsageReport["step"], startsAt: string, dated: boolean) {
  if (step === "day" || step === "month") {
    // The date as the gateway's calendar has it, which no time zone moves. "26 Nov 2026" is cut to what's needed.
    const day = formatDay(startsAt.slice(0, 10));
    const name = step === "day" ? day.slice(0, -5) : day.slice(-8);
    return { axis: name, full: name };
  }
  const full = formatWhen(startsAt);
  // Of one day, the time is enough: "20 Dec 2026, 14:30:05", cut to the time.
  return { axis: dated ? full : formatFullTime(startsAt).slice(-8, -3), full };
}
