import type { AppBudget } from "../../api";
import { formatMoney } from "../../shared/formatMoney";
import { formatDay } from "../../shared/formatWhen";
import { TableBox } from "../../shared/TableBox";

// What's left of a provider's budget, drawn and in words, and the months gone by.
export default function BudgetMoney({ budget, deleted }: { budget: AppBudget; deleted: boolean }) {
  const { left, reserved, months } = budget;
  // The bar's full length: the monthly amount, or more when earlier money was carried into this month.
  const full = Math.max(Number(budget.monthly_amount), Number(left) + Number(months[0].spent)) || 1;
  const width = (amount: number) => `${(Math.max(0, amount) / full) * 100}%`;

  return (
    <>
      <div className="bar" aria-hidden="true">
        <i style={{ width: width(Number(left) - Number(reserved)) }} />
        <i style={{ width: width(Number(reserved)) }} />
      </div>
      <p className="help">
        <b>{formatMoney(left)} left</b> · {formatMoney(reserved)} reserved by requests still waiting
        {!deleted && " · unspent money carries into next month"}
      </p>
      <PastMonths months={months.filter((month) => month.ended)} />
    </>
  );
}

// Named by its first day: a budget's month isn't a calendar month, and two can fall in one.
function PastMonths({ months }: { months: AppBudget["months"] }) {
  return (
    <TableBox>
      <thead>
        <tr>
          <th>Past months</th>
          <th>Added</th>
          <th>Spent</th>
        </tr>
      </thead>
      <tbody>
        {!months.length && (
          <tr>
            <td colSpan={3} className="muted">
              None yet
            </td>
          </tr>
        )}
        {months.map((month) => (
          <tr key={month.starts_on}>
            <td>From {formatDay(month.starts_on)}</td>
            <td>{formatMoney(month.added)}</td>
            <td>{formatMoney(month.spent)}</td>
          </tr>
        ))}
      </tbody>
    </TableBox>
  );
}
