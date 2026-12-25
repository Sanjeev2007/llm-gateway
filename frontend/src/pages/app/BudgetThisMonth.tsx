// The app's Usage tab: what's left of each provider's budget, and where its alert is.
import type { AppBudget, AppDetails } from "../../api";
import { formatCost, formatMoney } from "../../shared/formatMoney";
import { toned } from "../../shared/metal/tones";
import { PROVIDERS, PROVIDER_LABELS } from "../../shared/providers";
import { BudgetBar, spentThisMonth } from "./BudgetMoney";
import "./BudgetThisMonth.css";

export default function BudgetThisMonth({ app }: { app: AppDetails }) {
  return (
    <section className="card budget-month">
      <div className="card-h">
        <h2>Budget this month</h2>
        <span className="key toned" style={toned("band-ok")}>Left</span>
        <span className="alert-key">▏Alert</span>
      </div>
      <div className="providers">
        {PROVIDERS.map((provider) => {
          const budget = app.budgets.find((one) => one.provider === provider);
          return (
            <div key={provider}>
              {PROVIDER_LABELS[provider]}
              {budget ? <Money budget={budget} deleted={app.deleted} /> : <p>No budget</p>}
            </div>
          );
        })}
      </div>
    </section>
  );
}

function Money({ budget, deleted }: { budget: AppBudget; deleted: boolean }) {
  const spent = spentThisMonth(budget, deleted);
  // Under 10 cents, two decimals would say little.
  const saidSpent = Number(spent) > 0 && Number(spent) < 0.1 ? formatCost(spent) : formatMoney(spent);
  const alert = budget.alert_amount === null ? "no alert" : `alert at ${formatMoney(budget.alert_amount)}`;

  return (
    <>
      <BudgetBar budget={budget} deleted={deleted} alert />
      <p>
        <b>{formatMoney(budget.left)} left</b>{" "}
        <span>
          · {saidSpent} spent · {formatMoney(budget.reserved)} reserved · {alert}
        </span>
      </p>
    </>
  );
}
