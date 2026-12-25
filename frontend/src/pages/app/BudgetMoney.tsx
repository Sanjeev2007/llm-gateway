import type { AppBudget } from "../../api";
import { formatMoney } from "../../shared/formatMoney";
import { toned } from "../../shared/metal/tones";
import { formatDay } from "../../shared/formatWhen";
import "./BudgetMoney.css";

// What counts as spent this month. A budget that stopped or is $0 gets no new month, so its newest one is long
// over. A deleted app's counts as ended at once, and what it spent in it stays.
export function spentThisMonth({ months: [newest] }: AppBudget, deleted: boolean) {
  return newest.ended && !deleted ? "0" : newest.spent;
}

interface BudgetBarProps {
  budget: AppBudget;
  deleted: boolean; // the app is
  alert?: boolean;
}

/** Left, then reserved, as parts of one bar. With `alert`, a mark where the alert is. */
export function BudgetBar({ budget, deleted, alert }: BudgetBarProps) {
  const { left, reserved } = budget;
  const spent = spentThisMonth(budget, deleted);
  // The bar's full length: the monthly amount, or more when earlier money was carried into this month.
  const full = Math.max(Number(budget.monthly_amount), Number(left) + Number(spent)) || 1;
  const along = (amount: number) => `${Math.min(100, (Math.max(0, amount) / full) * 100)}%`;

  return (
    <div className="bar" aria-hidden="true">
      {/* One box around the two, so that they grow from the bar's left end as one. */}
      <span className="widen">
        <i className="toned" style={{ ...toned("band-ok"), width: along(Number(left) - Number(reserved)) }} />
        <i className="toned" style={{ ...toned("a1"), width: along(Number(reserved)) }} />
      </span>
      {alert && budget.alert_amount !== null && <u style={{ left: along(Number(budget.alert_amount)) }} />}
    </div>
  );
}

// What's left of a provider's budget, drawn and in words, and the months gone by.
export default function BudgetMoney({ budget, deleted }: { budget: AppBudget; deleted: boolean }) {
  const { left, reserved, months } = budget;

  return (
    <>
      <BudgetBar budget={budget} deleted={deleted} />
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
