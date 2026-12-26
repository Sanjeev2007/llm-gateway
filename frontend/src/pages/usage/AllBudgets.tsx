// "Budget this month" of all apps: a bar per app and provider, those that run out first at the top.
import { useCallback } from "react";
import { getBudgetBars, type BudgetBarOfApp } from "../../api";
import { BudgetBar, BudgetWords } from "../../shared/BudgetBar";
import { formatDay } from "../../shared/formatWhen";
import { LinkRow } from "../../shared/LinkRow";
import { LoadingCards } from "../../shared/LoadingCards";
import { LoadMore } from "../../shared/LoadMore";
import { toned } from "../../shared/metal/tones";
import { NameCell } from "../../shared/NameCell";
import { PROVIDER_LABELS } from "../../shared/providers";
import { TableBox } from "../../shared/TableBox";
import { Unreachable } from "../../shared/Unreachable";
import { useList } from "../../shared/useList";
import "./AllBudgets.css";

const FIRST_BARS = 12;
const MORE_BARS = 50;

export default function AllBudgets() {
  const load = useCallback(() => getBudgetBars(FIRST_BARS), []);
  const { list, firstPage, reload, loadMore } = useList(load);

  if (list.state === "loading") return <LoadingCards count={1} />;
  if (list.state === "failed") return <Unreachable underTitle onTryAgain={reload} />;
  const { budgets, more } = list.data;
  if (!budgets.length) return null;

  return (
    <section className="card all-budgets">
      <div className="card-h">
        <h2>Budget this month</h2>
        <span className="key toned" style={toned("band-ok")}>Left</span>
        <span className="alert-key">▏Alert</span>
        <span className="total">runs out first at the top</span>
      </div>
      <TableBox>
        <thead>
          <tr>
            <th>App</th>
            <th>This month</th>
            <th>At this rate</th>
            <th className="go" />
          </tr>
        </thead>
        <tbody>
          {budgets.map((budget) => (
            <LinkRow
              key={`${budget.app.id} ${budget.provider}`}
              to={`/apps/${budget.app.id}`}
              first={<NameCell name={budget.app.name} detail={PROVIDER_LABELS[budget.provider]} />}
            >
              <td className="money">
                <BudgetBar budget={budget} alert />
                <BudgetWords budget={budget} />
              </td>
              <td className="muted">{atThisRate(budget)}</td>
            </LinkRow>
          ))}
        </tbody>
      </TableBox>
      {more && (
        <LoadMore
          firstPage={firstPage}
          // All of them again, with more: the order can have changed meanwhile.
          onPress={() => loadMore((shown) => getBudgetBars(shown.budgets.length + MORE_BARS), (_, next) => next)}
        />
      )}
    </section>
  );
}

// Nothing while nothing was spent, or the month began today.
function atThisRate({ left, runs_out_on, next_top_up_on }: BudgetBarOfApp) {
  if (Number(left) <= 0) return "Nothing left";
  if (runs_out_on === null) return null;
  // The gateway's days as text, "2027-01-03", are in order as texts too.
  if (next_top_up_on !== null && runs_out_on >= next_top_up_on) {
    return `Lasts until the top-up on ${formatDay(next_top_up_on)}`;
  }
  return `Runs out on ${formatDay(runs_out_on)}`;
}
