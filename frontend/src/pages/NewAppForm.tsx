import { Button } from "@ui-sdk/react/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "@ui-sdk/react/dialog";
import { useRef, useState, type ComponentProps } from "react";
import { flushSync } from "react-dom";
import { useNavigate } from "react-router";
import { checkAppName, createApp, GatewayError, type NewApp, type Provider } from "../api";
import Icon, { PLUS_SHAPE } from "../Icon";
import AlertSlider from "../shared/AlertSlider";
import { amountProblem, appNameProblem, emailProblem, textProblem } from "../shared/boxChecks";
import { CheckedBox } from "../shared/CheckedBox";
import { areYouSure } from "../shared/ConfirmBox";
import { ErrorMessage } from "../shared/ErrorMessage";
import { formatCount } from "../shared/formatCount";
import { popUp } from "../shared/PopUp";
import { PROVIDERS, PROVIDER_LABELS } from "../shared/providers";
import { useGatewayProblem } from "../shared/useGatewayProblem";
import { useOnScreen } from "../shared/useOnScreen";
import "./NewAppForm.css";

const LIMITS = [
  ["requests_per_minute", "Requests per minute"],
  ["tokens_per_minute", "Tokens per minute"],
  ["max_running", "Most running at once"],
] as const;
// The gateway's own largest limit.
const MAX_LIMIT = 2_147_483_647;
const TWICE = "the same email is there twice";
const NO_DEVELOPER = "at least one developer is needed";

const EMPTY = {
  name: "",
  developers: [{ name: "", email: "" }],
  budgets: Object.fromEntries(PROVIDERS.map((provider) => [provider, { monthly: "", alert: "" }])) as Record<
    Provider,
    { monthly: string; alert: string }
  >,
  limits: { requests_per_minute: "60", tokens_per_minute: "60000", max_running: "5" },
};
type Typed = typeof EMPTY;
// A message by the box it belongs to. "form" is one that fits no box.
type Problems = Record<string, string>;

function asSent({ name, developers, budgets, limits }: Typed): NewApp {
  return {
    name: name.trim(),
    developers: developers
      .map((developer) => ({ name: developer.name.trim(), email: developer.email.trim() }))
      // A row that was added and left empty doesn't count.
      .filter((developer) => developer.name || developer.email),
    budgets: PROVIDERS.map((provider) => ({
      provider,
      monthly_amount: budgets[provider].monthly.trim(),
      alert_amount: budgets[provider].alert.trim() || null,
    })),
    requests_per_minute: Number(limits.requests_per_minute),
    tokens_per_minute: Number(limits.tokens_per_minute),
    max_running: Number(limits.max_running),
  };
}

// What can be checked here, so that the message shows next to its box: the gateway's doesn't say which row or provider.
function findProblems(typed: Typed) {
  const problems: Problems = {};
  // A box with nothing wrong has no entry.
  const check = (box: string, problem: string | undefined) => {
    if (problem) problems[box] = problem;
  };
  const { name, developers, budgets } = asSent(typed);

  check("name", appNameProblem(name));

  if (!developers.length) problems["developer-0-name"] = NO_DEVELOPER;
  const emails: string[] = [];
  typed.developers.forEach((developer, row) => {
    const [person, email] = [developer.name.trim(), developer.email.trim().toLowerCase()];
    if (!person && !email) return;
    check(`developer-${row}-name`, textProblem(person));
    check(`developer-${row}-email`, emailProblem(email) ?? (emails.includes(email) ? TWICE : undefined));
    emails.push(email);
  });

  for (const { provider, monthly_amount, alert_amount } of budgets) {
    check(`${provider}-monthly`, amountProblem(monthly_amount));
    if (alert_amount !== null) check(`${provider}-alert`, amountProblem(alert_amount));
  }

  for (const [limit] of LIMITS) {
    const text = typed.limits[limit].trim();
    if (!/^[1-9]\d*$/.test(text)) problems[limit] = "must be a whole number, 1 or more";
    else if (Number(text) > MAX_LIMIT) problems[limit] = `must be at most ${formatCount(MAX_LIMIT)}`;
  }
  return problems;
}

// The messages left after typing in one box: its own goes, and the one of the form as a whole.
function withoutTyped(problems: Problems, box: string, { developers }: Typed) {
  // The email in that row, as it was before this key press.
  const emailOf = (name: string) => developers[Number(name.split("-")[1])]?.email.trim().toLowerCase();
  return Object.fromEntries(
    Object.entries(problems).filter(([name, message]) => {
      if (name === box || name === "form") return false;
      // "Twice" is about two rows and shows at the second: typing the other email ends it too.
      return !(message === TWICE && box.endsWith("-email") && emailOf(name) === emailOf(box));
    })
  );
}

/** The New app button and the box it opens. For admins only. */
export default function NewAppForm() {
  const navigate = useNavigate();
  const onScreen = useOnScreen();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState(EMPTY);
  const [problems, setProblems] = useState<Problems>({});
  // The boxes typed in since the form was opened. Only they are checked before Save.
  const [typedIn, setTypedIn] = useState(new Set<string>());
  const [saving, setSaving] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const filled = JSON.stringify(typed) !== JSON.stringify(EMPTY);
  const found = findProblems(typed);
  const typing: Problems = Object.fromEntries(Object.entries(found).filter(([box]) => typedIn.has(box)));
  // Save says this at the first name. If that box wasn't reached, it's said at a developer's box that was.
  if (found["developer-0-name"] === NO_DEVELOPER && !typedIn.has("developer-0-name")) {
    const reached = [...typedIn].find((box) => box.startsWith("developer-"));
    if (reached) typing[reached] = NO_DEVELOPER;
  }
  // Not while saving, or the app's own name, just saved, would be called taken.
  const taken = useGatewayProblem(open && !saving && !found.name ? typed.name : undefined, (name) =>
    checkAppName(name.trim(), null)
  );
  const boxes: Checked = { refused: taken ? { ...problems, name: taken } : problems, typing };

  // For what Save app finds. The first box with a message gets the cursor, which also scrolls it into view.
  function showProblems(found: Problems) {
    // Drawn at once, so that the box is already marked when it's looked for.
    flushSync(() => setProblems(found));
    form.current?.querySelector<HTMLElement>('input[aria-invalid="true"]')?.focus();
  }

  // A box was typed in, or set by its slider.
  function typedInto(box: string) {
    setProblems((shown) => withoutTyped(shown, box, typed));
    setTypedIn((before) => new Set(before).add(box));
  }

  function start() {
    setTyped(EMPTY);
    setProblems({});
    setTypedIn(new Set());
    setOpen(true);
  }

  // Escape or a click outside: a filled-in form isn't lost without asking.
  async function askToClose() {
    if (!saving && (await areYouSure("Close without saving?", "What you typed will be lost."))) {
      setOpen(false);
    }
  }

  async function save() {
    const wrong = taken ? { ...found, name: taken } : found;
    showProblems(wrong);
    if (Object.keys(wrong).length) {
      return;
    }
    setSaving(true);
    try {
      const app = await createApp(asSent(typed));
      setOpen(false);
      popUp("App saved. Next: create its key.");
      // The browser's Back button may have left the page while the gateway was saving.
      if (onScreen.current) {
        navigate(`/apps/${app.id}?tab=settings`); // where its key is made
      }
    } catch (refusal) {
      if (!(refusal instanceof GatewayError)) {
        throw refusal;
      }
      // The only thing that can be taken here is the name.
      showProblems({ [refusal.type === "already_taken" ? "name" : "form"]: refusal.message });
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <Button data-variant="solid" onClick={start}>
        <Icon>{PLUS_SHAPE}</Icon>
        New app
      </Button>
      <Dialog open={open} onOpenChange={setOpen} dismissible={!saving && !filled} onDismissAttempt={askToClose}>
        <DialogContent className="new-app">
          <DialogTitle>New app</DialogTitle>
          <DialogDescription>
            Register an app that already exists. You'll create its key on the app's page.
          </DialogDescription>
          <form
            ref={form}
            noValidate
            // Every box's change comes through here, under the name its message is kept by.
            onChange={(event) => {
              const box = (event.target as Element).getAttribute("name");
              // A slider has no name. It says itself which box it set.
              if (box) typedInto(box);
            }}
            onSubmit={(event) => {
              event.preventDefault();
              save();
            }}
          >
            <Box
              label="Name"
              placeholder="e.g. Survey chat"
              help="Must be unique. Old names of renamed apps stay taken."
              name="name"
              boxes={boxes}
              value={typed.name}
              onChange={(event) => setTyped({ ...typed, name: event.currentTarget.value })}
            />

            <Developers
              developers={typed.developers}
              boxes={boxes}
              onChange={(developers) => setTyped({ ...typed, developers })}
            />
            <Budgets
              budgets={typed.budgets}
              boxes={boxes}
              onChange={(budgets) => setTyped({ ...typed, budgets })}
              onSlide={typedInto}
            />
            <Limits limits={typed.limits} boxes={boxes} onChange={(limits) => setTyped({ ...typed, limits })} />

            <div className="dialog-buttons">
              {/* Here, because these stay in view however far the form is scrolled. */}
              {problems.form && <ErrorMessage>{problems.form}</ErrorMessage>}
              <DialogClose disabled={saving}>Cancel</DialogClose>
              <Button type="submit" data-variant="solid" disabled={saving}>
                Save app
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

// The messages of the whole form: what Save or the gateway found, and what's wrong with the boxes typed in.
type Checked = Record<"refused" | "typing", Problems>;

// One group of boxes: what's typed in it, and the form's messages.
interface GroupProps<Value> {
  boxes: Checked;
  onChange: (value: Value) => void;
}

function Developers({ developers, boxes, onChange }: GroupProps<Typed["developers"]> & Pick<Typed, "developers">) {
  function change(row: number, typed: Partial<Typed["developers"][number]>) {
    onChange(developers.map((developer, i) => (i === row ? { ...developer, ...typed } : developer)));
  }

  return (
    <>
      <h3>Developers</h3>
      {developers.map((developer, row) => (
        <div className="two" key={row}>
          <Box
            label="Developer name"
            placeholder="Name"
            // Only an added row takes the cursor: the first one is there from the start.
            autoFocus={row > 0}
            name={`developer-${row}-name`}
            boxes={boxes}
            value={developer.name}
            onChange={(event) => change(row, { name: event.currentTarget.value })}
          />
          <Box
            label="Developer email"
            type="email"
            placeholder="Email"
            name={`developer-${row}-email`}
            boxes={boxes}
            value={developer.email}
            onChange={(event) => change(row, { email: event.currentTarget.value })}
          />
        </div>
      ))}
      <Button type="button" className="add-developer" onClick={() => onChange([...developers, { name: "", email: "" }])}>
        + Add another developer
      </Button>
    </>
  );
}

type BudgetsProps = GroupProps<Typed["budgets"]> & Pick<Typed, "budgets"> & { onSlide: (box: string) => void };

function Budgets({ budgets, boxes, onChange, onSlide }: BudgetsProps) {
  function change(provider: Provider, typed: Partial<Typed["budgets"][Provider]>) {
    onChange({ ...budgets, [provider]: { ...budgets[provider], ...typed } });
  }

  return (
    <>
      <h3>
        Budgets, in dollars
        <small>Every provider needs a monthly amount. $0 means the app can't use it.</small>
      </h3>
      {PROVIDERS.map((provider) => (
        <div className="provider" key={provider}>
          <b>
            {PROVIDER_LABELS[provider]}
            {provider === "northwind" && <small>fake, pretend money</small>}
          </b>
          <Box
            label="Monthly amount"
            aria-label={`${PROVIDER_LABELS[provider]} monthly amount`}
            inputMode="decimal"
            placeholder="0.00"
            name={`${provider}-monthly`}
            boxes={boxes}
            value={budgets[provider].monthly}
            onChange={(event) => change(provider, { monthly: event.currentTarget.value })}
          />
          <Box
            label="Alert when left drops to"
            aria-label={`${PROVIDER_LABELS[provider]} alert when left drops to`}
            inputMode="decimal"
            placeholder="0.00"
            name={`${provider}-alert`}
            boxes={boxes}
            value={budgets[provider].alert}
            onChange={(event) => change(provider, { alert: event.currentTarget.value })}
          />
          <AlertSlider
            provider={provider}
            monthly={budgets[provider].monthly}
            alert={budgets[provider].alert}
            onChange={(alert) => {
              change(provider, { alert });
              onSlide(`${provider}-alert`);
            }}
          />
        </div>
      ))}
    </>
  );
}

function Limits({ limits, boxes, onChange }: GroupProps<Typed["limits"]> & Pick<Typed, "limits">) {
  return (
    <>
      <h3>Limits</h3>
      <div className="three">
        {LIMITS.map(([limit, label]) => (
          <Box
            key={limit}
            label={label}
            inputMode="numeric"
            name={limit}
            boxes={boxes}
            value={limits[limit]}
            onChange={(event) => onChange({ ...limits, [limit]: event.currentTarget.value })}
          />
        ))}
      </div>
    </>
  );
}

type BoxProps = Omit<ComponentProps<typeof CheckedBox>, "problem" | "refused"> & { name: string; boxes: Checked };

// A box of this form, with the messages kept under its name.
function Box({ boxes, ...box }: BoxProps) {
  return <CheckedBox {...box} refused={boxes.refused[box.name]} problem={boxes.typing[box.name]} />;
}
