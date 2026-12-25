import type { AppBudget } from "../../api";
import { formatMoney } from "../../shared/formatMoney";
import { formatDay } from "../../shared/formatWhen";
import "./BudgetMoney.css";

interface BudgetBarProps {
  budget: AppBudget;
  alert?: boolean;
  spent?: string; // what's counted as spent this month, where that isn't the newest month's
}

/** Left, then reserved, as parts of one bar. With `alert`, a mark where the alert is. */
export function BudgetBar({ budget, alert, spent = budget.months[0].spent }: BudgetBarProps) {
  const { left, reserved } = budget;
  // The bar's full length: the monthly amount, or more when earlier money was carried into this month.
  const full = Math.max(Number(budget.monthly_amount), Number(left) + Number(spent)) || 1;
  const along = (amount: number) => `${Math.min(100, (Math.max(0, amount) / full) * 100)}%`;

  return (
    <div className="bar" aria-hidden="true">
      <i style={{ width: along(Number(left) - Number(reserved)) }} />
      <i style={{ width: along(Number(reserved)) }} />
      {alert && budget.alert_amount !== null && <u style={{ left: along(Number(budget.alert_amount)) }} />}
    </div>
  );
}

// What's left of a provider's budget, drawn and in words, and the months gone by.
export default function BudgetMoney({ budget }: { budget: AppBudget }) {
  const { left, reserved, months } = budget;

  return (
    <>
      <BudgetBar budget={budget} />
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
