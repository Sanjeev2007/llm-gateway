// A budget's bar and its numbers in words: on an app's page, and for all apps on the Usage page.
import { formatCost, formatMoney } from "./formatMoney";
import { toned } from "./metal/tones";
import "./BudgetBar.css";

export interface BarMoney {
  monthly_amount: string;
  alert_amount: string | null;
  left: string; // with what's reserved
  reserved: string;
  spent: string; // this month
}

/** Left, then reserved, as parts of one bar. With `alert`, a mark where the alert is. */
export function BudgetBar({ budget, alert }: { budget: BarMoney; alert?: boolean }) {
  const { left, reserved, spent } = budget;
  // The bar's full length: the monthly amount, or more when earlier money was carried into this month.
  const full = Math.max(Number(budget.monthly_amount), Number(left) + Number(spent)) || 1;
  const along = (amount: number) => `${Math.min(100, (Math.max(0, amount) / full) * 100)}%`;

  return (
    <div className="bar budget-bar" aria-hidden="true">
      {/* One box around the two, so that they grow from the bar's left end as one. */}
      <span className="widen">
        <i className="toned" style={{ ...toned("band-ok"), width: along(Number(left) - Number(reserved)) }} />
        <i className="toned" style={{ ...toned("a1"), width: along(Number(reserved)) }} />
      </span>
      {alert && budget.alert_amount !== null && <u style={{ left: along(Number(budget.alert_amount)) }} />}
    </div>
  );
}

export function BudgetWords({ budget }: { budget: BarMoney }) {
  const { spent } = budget;
  // Under 10 cents, two decimals would say little.
  const saidSpent = Number(spent) > 0 && Number(spent) < 0.1 ? formatCost(spent) : formatMoney(spent);
  const alert = budget.alert_amount === null ? "no alert" : `alert at ${formatMoney(budget.alert_amount)}`;

  return (
    <p>
      <b>{formatMoney(budget.left)} left</b>{" "}
      <span>
        · {saidSpent} spent · {formatMoney(budget.reserved)} reserved · {alert}
      </span>
    </p>
  );
}
