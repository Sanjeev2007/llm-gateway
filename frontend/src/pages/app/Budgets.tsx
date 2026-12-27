import { Button } from "@ui-sdk/react/button";
import { useState } from "react";
import { setBudgets, type AppBudget, type BudgetChange, type Provider } from "../../api";
import AlertSlider from "../../shared/AlertSlider";
import { amountProblem } from "../../shared/boxChecks";
import { CheckedBox } from "../../shared/CheckedBox";
import { formatMoney } from "../../shared/formatMoney";
import { PROVIDERS, PROVIDER_LABELS } from "../../shared/providers";
import type { PartProps } from "../AppPage";
import BudgetMoney from "./BudgetMoney";

// The two boxes of a provider, named as the gateway names them.
const BOXES = ["monthly_amount", "alert_amount"] as const;
type Box = (typeof BOXES)[number];
type Boxes = Record<Box, string>;
const LABELS: Boxes = { monthly_amount: "Monthly amount", alert_amount: "Alert when left drops to" };
// What was typed, only in the boxes that were edited. The others show what's saved.
type Typed = Partial<Record<Provider, Partial<Boxes>>>;
// A message by the box it belongs to.
type Problems = Partial<Record<`${Provider}-${Box}`, string>>;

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
function drop(typed: Typed, provider: Provider, box: Box): Typed {
  const boxes = { ...typed[provider] };
  delete boxes[box];
  return { ...typed, [provider]: boxes };
}

// The mark on a budget that has an alert. The gateway says that it does, and this only picks the word. One that gets
// top-ups and whose newest month is over has stopped, and is only that. Every other one with an alert is low.
function Warning({ budget: { monthly_amount, months } }: { budget: AppBudget }) {
  const stopped = Number(monthly_amount) > 0 && months[0].ended;
  return <span className="pill warn">{stopped ? "Top-ups stopped" : "Low"}</span>;
}

// Each provider's monthly amount and alert level, what's left of it, and the months gone by.
export default function Budgets({ app, canChange, act }: PartProps) {
  const [typed, setTyped] = useState<Typed>({});
  const [problems, setProblems] = useState<Problems>({});
  // Kept apart from `typed`, which forgets a box that's emptied again where nothing is saved.
  const [typedIn, setTypedIn] = useState(new Set<string>());
  // What `typed` was when Save was pressed, for as long as it's being saved.
  const [saving, setSaving] = useState<Typed>({});
  const isSaving = (provider: Provider, box: Box) => saving[provider]?.[box] !== undefined;
  const rows = PROVIDERS.map((provider) => {
    const budget = app.budgets.find((one) => one.provider === provider);
    const saved = asSaved(budget);
    const boxes = { ...saved, ...typed[provider] };
    return { provider, budget, saved, boxes, changed: BOXES.filter((box) => !isSame(boxes[box], saved[box])) };
  });
  const changes = rows.filter((row) => row.changed.length);
  const found = findProblems();
  // Before Save, only the boxes that were typed in say what's wrong with them.
  const typing: Problems = Object.fromEntries(Object.entries(found).filter(([name]) => typedIn.has(name)));

  function edit(provider: Provider, box: Box, text: string, saved: string) {
    setProblems((now) => ({ ...now, [`${provider}-${box}`]: undefined }));
    setTypedIn((before) => new Set(before).add(`${provider}-${box}`));
    // A saved amount typed back is forgotten, so that it follows another admin's change. Not in a box that's being
    // saved: it's then an undo of what's being saved.
    const forget = text === saved && !isSaving(provider, box);
    setTyped((now) => (forget ? drop(now, provider, box) : { ...now, [provider]: { ...now[provider], [box]: text } }));
  }

  // "50" for a saved "50.00" is only dropped once the box is left, or it couldn't be typed past.
  function leave(provider: Provider, box: Box, saved: string) {
    if (isSaving(provider, box)) return; // as in edit()
    setTyped((now) => (isSame(now[provider]?.[box] ?? saved, saved) ? drop(now, provider, box) : now));
  }

  // What can be checked here, as on the New app form, so that the message shows next to its box.
  function findProblems() {
    const found: Problems = {};
    for (const { provider, budget, boxes, changed } of changes) {
      const [monthly, alert] = [boxes.monthly_amount.trim(), boxes.alert_amount.trim()];
      const problems = {
        // A provider without a budget needs a monthly amount.
        monthly_amount: !budget || changed.includes("monthly_amount") ? amountProblem(monthly) : undefined,
        alert_amount: changed.includes("alert_amount") && alert ? amountProblem(alert) : undefined,
      };
      // A box with nothing wrong has no entry.
      for (const box of BOXES) if (problems[box]) found[`${provider}-${box}`] = problems[box];
    }
    return found;
  }

  async function save() {
    setProblems(found);
    const [first] = Object.keys(found);
    if (first) {
      document.getElementById(first)?.focus(); // which also scrolls it into view
      return;
    }
    const sent = typed;
    // Only what was changed, so that another admin's change of the rest stays.
    const amounts = changes.map(({ provider, boxes, changed }) => {
      const change: BudgetChange = { provider };
      for (const box of changed) change[box] = boxes[box].trim();
      if (change.alert_amount === "") change.alert_amount = null; // empty: no alert
      return change;
    });
    setSaving(sent);
    const worked = await act(() => setBudgets(app.id, amounts), "Budgets saved · logged in the audit");
    setSaving({});
    if (worked) {
      // Something else may have been typed while these were being saved: that stays.
      setTyped((now) => {
        let left = now;
        for (const provider of PROVIDERS) {
          for (const box of BOXES) {
            if (now[provider]?.[box] === sent[provider]?.[box]) left = drop(left, provider, box);
          }
        }
        return left;
      });
    }
  }

  return (
    <>
      <h2 id="budgets" className="section-title">
        Budgets {!app.deleted && <span className="note">Unspent money carries into next month.</span>}
      </h2>
      {/* Enter in a box presses Save. */}
      <form className="card section budgets" noValidate onSubmit={(event) => event.preventDefault()}>
        {rows.map(({ provider, budget, saved, boxes }) => (
          <div className="frow" key={provider}>
            <b>
              {PROVIDER_LABELS[provider]}
              {provider === "northwind" && <span className="pill">Fake</span>}
              {budget?.in_warning && <Warning budget={budget} />}
            </b>
            <div>
              {canChange ? (
                <>
                  <AmountBoxes
                    provider={provider}
                    boxes={boxes}
                    refused={problems}
                    typing={typing}
                    onChange={(box, text) => edit(provider, box, text, saved[box])}
                    onLeave={(box) => leave(provider, box, saved[box])}
                  />
                  <AlertSlider
                    provider={provider}
                    monthly={boxes.monthly_amount}
                    alert={boxes.alert_amount}
                    onChange={(text) => edit(provider, "alert_amount", text, saved.alert_amount)}
                  />
                </>
              ) : (
                budget && <Amounts budget={budget} />
              )}
              {budget ? (
                <BudgetMoney budget={budget} deleted={app.deleted} />
              ) : (
                <p className="help">No budget, so the app can't use {PROVIDER_LABELS[provider]}.</p>
              )}
            </div>
          </div>
        ))}
        {canChange && (
          <div className="form-foot">
            <p className="help first">A higher monthly amount counts right away. A lower one counts from the next month.</p>
            {changes.length > 0 && (
              <Button type="submit" data-variant="solid" onClick={save}>
                Save
              </Button>
            )}
          </div>
        )}
      </form>
    </>
  );
}

interface AmountBoxesProps {
  provider: Provider;
  boxes: Boxes;
  refused: Problems; // what Save found
  typing: Problems; // what's wrong with the boxes typed in
  onChange: (box: Box, text: string) => void;
  onLeave: (box: Box) => void;
}

function AmountBoxes({ provider, boxes, refused, typing, onChange, onLeave }: AmountBoxesProps) {
  return (
    <div className="amounts">
      {BOXES.map((box) => (
        <CheckedBox
          key={box}
          label={LABELS[box]}
          labelClass="help"
          id={`${provider}-${box}`}
          aria-label={`${PROVIDER_LABELS[provider]} ${LABELS[box].toLowerCase()}`}
          inputMode="decimal"
          value={boxes[box]}
          onChange={(event) => onChange(box, event.currentTarget.value)}
          onBlur={() => onLeave(box)}
          refused={refused[`${provider}-${box}`]}
          problem={typing[`${provider}-${box}`]}
        />
      ))}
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
