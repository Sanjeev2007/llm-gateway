import type { AppBudget } from "../../api";
import { formatMoney } from "../../shared/formatMoney";
import { BudgetBar } from "../../shared/BudgetBar";
import { formatDay } from "../../shared/formatWhen";

// What counts as spent this month. A budget that stopped or is $0 gets no new month, so its newest one is long
// over. A deleted app's counts as ended at once, and what it spent in it stays.
export function spentThisMonth({ months: [newest] }: AppBudget, deleted: boolean) {
  return newest.ended && !deleted ? "0" : newest.spent;
}

// What's left of a provider's budget, drawn and in words, and the months gone by.
export default function BudgetMoney({ budget, deleted }: { budget: AppBudget; deleted: boolean }) {
  const { left, reserved, months } = budget;

  return (
    <>
      <BudgetBar budget={{ ...budget, spent: spentThisMonth(budget, deleted) }} />
      <p className="help">
        <b>{formatMoney(left)} left</b> · {formatMoney(reserved)} reserved by requests still waiting
      </p>
      <PastMonths months={months.filter((month) => month.ended)} />
    </>
  );
}

// Named by its first day: a budget's month isn't a calendar month, and two can fall in one.
function PastMonths({ months }: { months: AppBudget["months"] }) {
  if (!months.length) {
    return null;
  }
  const told = months.map(
    (month) => `From ${formatDay(month.starts_on)} spent ${formatMoney(month.spent)} of ${formatMoney(month.added)}`
  );
  return <p className="help">Past months: {told.join(" · ")}</p>;
}
