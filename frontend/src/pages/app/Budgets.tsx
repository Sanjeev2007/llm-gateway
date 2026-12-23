import { Button } from "@ui-sdk/react/button";
import { Field, FieldError, FieldLabel } from "@ui-sdk/react/field";
import { Input } from "@ui-sdk/react/input";
import { useState } from "react";
import { setBudgets, type AppBudget, type AppDetails, type BudgetChange, type Company } from "../../api";
import { AMOUNT_RULE, isAmount } from "../../shared/amounts";
import { COMPANY_LABELS } from "../../shared/companies";
import { DemoTag } from "../../shared/DemoTag";
import { formatMoney } from "../../shared/formatMoney";
import { formatDay } from "../../shared/formatWhen";
import { TableBox } from "../../shared/TableBox";
import type { PartProps } from "../AppPage";

const COMPANIES = Object.keys(COMPANY_LABELS) as Company[];

// The two boxes of a company, named as the gateway names them.
const BOXES = ["monthly_amount", "alert_amount"] as const;
type Box = (typeof BOXES)[number];
type Boxes = Record<Box, string>;
const LABELS: Boxes = { monthly_amount: "Monthly amount", alert_amount: "Alert when left drops to" };
// What was typed, only in the boxes that were edited. The others show what's saved.
type Typed = Partial<Record<Company, Partial<Boxes>>>;
// A message by the box it belongs to.
type Problems = Partial<Record<`${Company}-${Box}`, string>>;

const asSaved = (budget?: AppBudget): Boxes => ({
  monthly_amount: budget?.monthly_amount ?? "",
  alert_amount: budget?.alert_amount ?? "",
});

// "50" and "50.00" are the same amount. What isn't written as an amount is a change.
function isSame(typed: string, saved: string) {
  const amount = typed.trim();
  return amount === saved || (/^\d+(\.\d+)?$/.test(amount) && saved !== "" && Number(amount) === Number(saved));
}

// `typed` without one box, which then shows what's saved.
function drop(typed: Typed, company: Company, box: Box): Typed {
  const boxes = { ...typed[company] };
  delete boxes[box];
  return { ...typed, [company]: boxes };
}

// Each company's monthly amount and alert level, what's left of it, and the months gone by.
export default function Budgets({ app, canChange, act }: PartProps) {
  const [typed, setTyped] = useState<Typed>({});
  const [problems, setProblems] = useState<Problems>({});
  const rows = COMPANIES.map((company) => {
    const budget = app.budgets.find((one) => one.company === company);
    const saved = asSaved(budget);
    const boxes = { ...saved, ...typed[company] };
    return { company, budget, saved, boxes, changed: BOXES.filter((box) => !isSame(boxes[box], saved[box])) };
  });
  const changes = rows.filter((row) => row.changed.length);

  function edit(company: Company, box: Box, text: string, saved: string) {
    setProblems((now) => ({ ...now, [`${company}-${box}`]: undefined }));
    setTyped((now) =>
      text === saved ? drop(now, company, box) : { ...now, [company]: { ...now[company], [box]: text } }
    );
  }

  // "50" for a saved "50.00" is only dropped once the box is left, or it couldn't be typed past.
  function leave(company: Company, box: Box, saved: string) {
    setTyped((now) => (isSame(now[company]?.[box] ?? saved, saved) ? drop(now, company, box) : now));
  }

  // What can be checked here, as on the New app form, so that the message shows next to its box.
  function findProblems() {
    const found: Problems = {};
    for (const { company, budget, boxes, changed } of changes) {
      const [monthly, alert] = [boxes.monthly_amount.trim(), boxes.alert_amount.trim()];
      // A company without a budget needs a monthly amount.
      if (!budget || changed.includes("monthly_amount")) {
        if (!monthly) found[`${company}-monthly_amount`] = "amount needed";
        else if (!isAmount(monthly)) found[`${company}-monthly_amount`] = AMOUNT_RULE;
      }
      if (changed.includes("alert_amount") && alert && !isAmount(alert)) found[`${company}-alert_amount`] = AMOUNT_RULE;
    }
    return found;
  }

  async function save() {
    const found = findProblems();
    setProblems(found);
    const [first] = Object.keys(found);
    if (first) {
      document.getElementById(first)?.focus(); // which also scrolls it into view
      return;
    }
    const sent = typed;
    // Only what was changed, so that another admin's change of the rest stays.
    const amounts = changes.map(({ company, boxes, changed }) => {
      const change: BudgetChange = { company };
      for (const box of changed) change[box] = boxes[box].trim();
      if (change.alert_amount === "") change.alert_amount = null; // empty: no alert
      return change;
    });
    if (await act(() => setBudgets(app.id, amounts), "Budgets saved · logged in the audit")) {
      // Something else may have been typed while these were being saved: that stays.
      setTyped((now) => {
        let left = now;
        for (const company of COMPANIES) {
          for (const box of BOXES) {
            if (now[company]?.[box] === sent[company]?.[box]) left = drop(left, company, box);
          }
        }
        return left;
      });
    }
  }

  return (
    <>
      <h2 className="section-title">
        Budgets {app.price_list === "demo" && <DemoTag />}
      </h2>
      {/* Enter in a box presses Save. */}
      <form className="card section budgets" noValidate onSubmit={(event) => event.preventDefault()}>
        {rows.map(({ company, budget, saved, boxes }) => (
          <div className="frow" key={company}>
            <b>
              {COMPANY_LABELS[company]}
              {company === "northwind" && <span className="pill">fake</span>}
            </b>
            <div>
              {canChange ? (
                <AmountBoxes
                  company={company}
                  boxes={boxes}
                  problems={problems}
                  onChange={(box, text) => edit(company, box, text, saved[box])}
                  onLeave={(box) => leave(company, box, saved[box])}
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
            <Button type="submit" data-variant="solid" disabled={!changes.length} onClick={save}>
              Save
            </Button>
          </div>
        )}
      </form>
    </>
  );
}

interface AmountBoxesProps {
  company: Company;
  boxes: Boxes;
  problems: Problems;
  onChange: (box: Box, text: string) => void;
  onLeave: (box: Box) => void;
}

function AmountBoxes({ company, boxes, problems, onChange, onLeave }: AmountBoxesProps) {
  return (
    <div className="amounts">
      {BOXES.map((box) => {
        const problem = problems[`${company}-${box}`];
        return (
          <Field key={box} invalid={!!problem}>
            <FieldLabel className="help">{LABELS[box]}</FieldLabel>
            <Input
              id={`${company}-${box}`}
              aria-label={`${COMPANY_LABELS[company]} ${LABELS[box].toLowerCase()}`}
              autoComplete="off"
              inputMode="decimal"
              value={boxes[box]}
              onChange={(event) => onChange(box, event.currentTarget.value)}
              onBlur={() => onLeave(box)}
            />
            {problem && <FieldError match>{problem}</FieldError>}
          </Field>
        );
      })}
    </div>
  );
}

// The same two, as values only.
function Amounts({ budget }: { budget: AppBudget }) {
  return (
    <dl className="amounts">
      <div>
        <dt className="help">{LABELS.monthly_amount}</dt>
        <dd>{formatMoney(budget.monthly_amount)}</dd>
      </div>
      <div>
        <dt className="help">{LABELS.alert_amount}</dt>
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
