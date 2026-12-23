import { Button } from "@ui-sdk/react/button";
import { Input } from "@ui-sdk/react/input";
import { useState } from "react";
import { setBudgets, type AppBudget, type AppDetails, type Company } from "../../api";
import { COMPANY_LABELS } from "../../shared/companies";
import { DemoTag } from "../../shared/DemoTag";
import { formatMoney } from "../../shared/formatMoney";
import { TableBox } from "../../shared/TableBox";
import type { PartProps } from "../AppPage";

const COMPANIES = Object.keys(COMPANY_LABELS) as Company[];

// What's in one company's two boxes.
interface Boxes {
  monthly: string;
  alert: string;
}

const asSaved = (budget?: AppBudget): Boxes => ({
  monthly: budget?.monthly_amount ?? "",
  alert: budget?.alert_amount ?? "",
});

// "50" and "50.00" are the same amount. What isn't written as an amount is a change, for the gateway to refuse.
function isSame(typed: string, saved: string) {
  const amount = typed.trim();
  return amount === saved || (/^\d+(\.\d+)?$/.test(amount) && saved !== "" && Number(amount) === Number(saved));
}

// Each company's monthly amount and alert level, what's left of it, and the months gone by.
export default function Budgets({ app, canChange, act }: PartProps) {
  // Only the companies something was typed for. The others show what's saved.
  const [typed, setTyped] = useState<Partial<Record<Company, Boxes>>>({});
  const budgets = COMPANIES.map((company) => {
    const budget = app.budgets.find((one) => one.company === company);
    return { company, budget, boxes: typed[company] ?? asSaved(budget) };
  });
  const changed = budgets.filter(({ budget, boxes }) => {
    const saved = asSaved(budget);
    return !isSame(boxes.monthly, saved.monthly) || !isSame(boxes.alert, saved.alert);
  });

  async function save() {
    const sent = typed;
    const amounts = changed.map(({ company, boxes }) => ({
      company,
      monthly_amount: boxes.monthly.trim(),
      alert_amount: boxes.alert.trim() || null, // empty: no alert
    }));
    if (await act(() => setBudgets(app.id, amounts), "Budgets saved · logged in the audit")) {
      // Something else may have been typed while these were being saved.
      setTyped((now) => (now === sent ? {} : now));
    }
  }

  return (
    <>
      <h2 className="section-title">
        Budgets {app.price_list === "demo" && <DemoTag />}
      </h2>
      {/* Enter in a box presses Save. */}
      <form className="card section budgets" noValidate onSubmit={(event) => event.preventDefault()}>
        {budgets.map(({ company, budget, boxes }) => (
          <div className="frow" key={company}>
            <b>
              {COMPANY_LABELS[company]}
              {company === "northwind" && <span className="pill">fake</span>}
            </b>
            <div>
              {canChange ? (
                <AmountBoxes
                  company={COMPANY_LABELS[company]}
                  boxes={boxes}
                  onChange={(now) => setTyped({ ...typed, [company]: now })}
                />
              ) : (
                budget && <Amounts budget={budget} />
              )}
              {budget ? (
                <Money budget={budget} deleted={app.deleted} />
              ) : (
                <p className="help">No budget, so the app can't use {COMPANY_LABELS[company]}.</p>
              )}
            </div>
          </div>
        ))}
        {canChange && (
          <div className="form-foot">
            <Button type="submit" data-variant="solid" disabled={!changed.length} onClick={save}>
              Save
            </Button>
          </div>
        )}
      </form>
    </>
  );
}

function AmountBoxes(props: { company: string; boxes: Boxes; onChange: (boxes: Boxes) => void }) {
  const { company, boxes, onChange } = props;
  return (
    <div className="amounts">
      <label>
        <span className="help">Monthly amount</span>
        <Input
          aria-label={`${company} monthly amount`}
          autoComplete="off"
          inputMode="decimal"
          value={boxes.monthly}
          onChange={(event) => onChange({ ...boxes, monthly: event.currentTarget.value })}
        />
      </label>
      <label>
        <span className="help">Alert when left drops to</span>
        <Input
          aria-label={`${company} alert when left drops to`}
          autoComplete="off"
          inputMode="decimal"
          value={boxes.alert}
          onChange={(event) => onChange({ ...boxes, alert: event.currentTarget.value })}
        />
      </label>
    </div>
  );
}

// The same two, as values only.
function Amounts({ budget }: { budget: AppBudget }) {
  return (
    <dl className="amounts">
      <div>
        <dt className="help">Monthly amount</dt>
        <dd>{formatMoney(budget.monthly_amount)}</dd>
      </div>
      <div>
        <dt className="help">Alert when left drops to</dt>
        <dd>{budget.alert_amount === null ? "No alert" : formatMoney(budget.alert_amount)}</dd>
      </div>
    </dl>
  );
}

// The bar, what's left and reserved, and the months.
function Money({ budget, deleted }: { budget: AppBudget; deleted: AppDetails["deleted"] }) {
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
      {/* A deleted app gets no more months, so its newest one is past too. */}
      <Months title={deleted ? "Months" : "Past months"} months={deleted ? months : months.slice(1)} />
    </>
  );
}

// "2026-11-23" is "November 2026".
function monthName(startsOn: string) {
  const [year, month] = startsOn.split("-").map(Number);
  return new Date(year, month - 1).toLocaleString("en-US", { month: "long", year: "numeric" });
}

function Months({ title, months }: { title: string; months: AppBudget["months"] }) {
  return (
    <TableBox>
      <thead>
        <tr>
          <th>{title}</th>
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
            <td>{monthName(month.starts_on)}</td>
            <td>{formatMoney(month.added)}</td>
            <td>{formatMoney(month.spent)}</td>
          </tr>
        ))}
      </tbody>
    </TableBox>
  );
}
