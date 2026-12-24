import { Button } from "@ui-sdk/react/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "@ui-sdk/react/dialog";
import { Field, FieldDescription, FieldError, FieldLabel } from "@ui-sdk/react/field";
import { Input } from "@ui-sdk/react/input";
import { useRef, useState, type ComponentProps } from "react";
import { flushSync } from "react-dom";
import { useNavigate } from "react-router";
import { createApp, GatewayError, type NewApp, type Provider } from "../api";
import Icon, { PLUS_SHAPE } from "../Icon";
import { AMOUNT_RULE, isAmount } from "../shared/amounts";
import { areYouSure } from "../shared/ConfirmBox";
import { ErrorMessage } from "../shared/ErrorMessage";
import { popUp } from "../shared/PopUp";
import { PROVIDERS, PROVIDER_LABELS } from "../shared/providers";
import { useOnScreen } from "../shared/useOnScreen";
import "./NewAppForm.css";

const LIMITS = [
  ["requests_per_minute", "Requests per minute"],
  ["tokens_per_minute", "Tokens per minute"],
  ["max_running", "Most running at once"],
] as const;
// The gateway's own largest limit and longest text.
const MAX_LIMIT = 2_147_483_647;
const MAX_LENGTH = 254;
const LENGTH_RULE = `must be at most ${MAX_LENGTH} characters`;
// The gateway's own rule for an email: change both together.
const EMAIL_SHAPE = /^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$/;
const TWICE = "the same email is there twice";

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

// Counted as the gateway counts: an emoji is one character, not two.
const isTooLong = (text: string) => [...text].length > MAX_LENGTH;

// What can be checked here, so that the message shows next to its box: the gateway's doesn't say which row or provider.
function findProblems(typed: Typed) {
  const problems: Problems = {};
  const { name, developers, budgets } = asSent(typed);

  if (!name) problems.name = "name needed";
  else if (!/[\p{L}\p{N}]/u.test(name)) problems.name = "an app name needs at least one letter or number";
  else if (isTooLong(name)) problems.name = LENGTH_RULE;

  if (!developers.length) problems["developer-0-name"] = "at least one developer is needed";
  const emails: string[] = [];
  typed.developers.forEach((developer, row) => {
    const [person, email] = [developer.name.trim(), developer.email.trim().toLowerCase()];
    if (!person && !email) return;
    if (!person) problems[`developer-${row}-name`] = "name needed";
    else if (isTooLong(person)) problems[`developer-${row}-name`] = LENGTH_RULE;
    if (!email) problems[`developer-${row}-email`] = "email needed";
    else if (isTooLong(email)) problems[`developer-${row}-email`] = LENGTH_RULE;
    else if (!EMAIL_SHAPE.test(email)) problems[`developer-${row}-email`] = "must look like name@company.com";
    else if (emails.includes(email)) problems[`developer-${row}-email`] = TWICE;
    emails.push(email);
  });

  for (const { provider, monthly_amount, alert_amount } of budgets) {
    if (!monthly_amount) problems[`${provider}-monthly`] = "amount needed";
    else if (!isAmount(monthly_amount)) problems[`${provider}-monthly`] = AMOUNT_RULE;
    if (alert_amount !== null && !isAmount(alert_amount)) problems[`${provider}-alert`] = AMOUNT_RULE;
  }

  for (const [limit] of LIMITS) {
    const text = typed.limits[limit].trim();
    if (!/^[1-9]\d*$/.test(text)) problems[limit] = "must be a whole number, 1 or more";
    else if (Number(text) > MAX_LIMIT) problems[limit] = `must be at most ${MAX_LIMIT.toLocaleString("en-US")}`;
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
  const [saving, setSaving] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const filled = JSON.stringify(typed) !== JSON.stringify(EMPTY);

  // For what Save app finds. The first box with a message gets the cursor, which also scrolls it into view.
  function showProblems(found: Problems) {
    // Drawn at once, so that the box is already marked when it's looked for.
    flushSync(() => setProblems(found));
    form.current?.querySelector<HTMLElement>('input[aria-invalid="true"]')?.focus();
  }

  function start() {
    setTyped(EMPTY);
    setProblems({});
    setOpen(true);
  }

  // Escape or a click outside: a filled-in form isn't lost without asking.
  async function askToClose() {
    if (!saving && (await areYouSure("Close without saving?", "What you typed will be lost."))) {
      setOpen(false);
    }
  }

  async function save() {
    const found = findProblems(typed);
    showProblems(found);
    if (Object.keys(found).length) {
      return;
    }
    setSaving(true);
    try {
      const app = await createApp(asSent(typed));
      setOpen(false);
      popUp("App saved. Next: create its key.");
      // The browser's Back button may have left the page while the gateway was saving.
      if (onScreen.current) {
        navigate(`/apps/${app.id}`);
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
      <Button className="new-app-button" data-variant="solid" onClick={start}>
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
              const box = (event.target as Element).getAttribute("name")!;
              setProblems((found) => withoutTyped(found, box, typed));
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
              problems={problems}
              value={typed.name}
              onChange={(event) => setTyped({ ...typed, name: event.currentTarget.value })}
            />

            <Developers
              developers={typed.developers}
              problems={problems}
              onChange={(developers) => setTyped({ ...typed, developers })}
            />
            <Budgets budgets={typed.budgets} problems={problems} onChange={(budgets) => setTyped({ ...typed, budgets })} />
            <Limits limits={typed.limits} problems={problems} onChange={(limits) => setTyped({ ...typed, limits })} />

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

// One group of boxes: what's typed in it, and the messages of the whole form.
interface GroupProps<Value> {
  problems: Problems;
  onChange: (value: Value) => void;
}

function Developers({ developers, problems, onChange }: GroupProps<Typed["developers"]> & Pick<Typed, "developers">) {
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
            problems={problems}
            value={developer.name}
            onChange={(event) => change(row, { name: event.currentTarget.value })}
          />
          <Box
            label="Developer email"
            type="email"
            placeholder="Email"
            name={`developer-${row}-email`}
            problems={problems}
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

function Budgets({ budgets, problems, onChange }: GroupProps<Typed["budgets"]> & Pick<Typed, "budgets">) {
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
            problems={problems}
            value={budgets[provider].monthly}
            onChange={(event) => change(provider, { monthly: event.currentTarget.value })}
          />
          <Box
            label="Alert when left drops to"
            aria-label={`${PROVIDER_LABELS[provider]} alert when left drops to`}
            inputMode="decimal"
            placeholder="0.00"
            name={`${provider}-alert`}
            problems={problems}
            value={budgets[provider].alert}
            onChange={(event) => change(provider, { alert: event.currentTarget.value })}
          />
        </div>
      ))}
    </>
  );
}

function Limits({ limits, problems, onChange }: GroupProps<Typed["limits"]> & Pick<Typed, "limits">) {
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
            problems={problems}
            value={limits[limit]}
            onChange={(event) => onChange({ ...limits, [limit]: event.currentTarget.value })}
          />
        ))}
      </div>
    </>
  );
}

type BoxProps = ComponentProps<typeof Input> & { label: string; help?: string; name: string; problems: Problems };

// One labelled box, with its help and its message under it.
function Box({ label, help, problems, ...input }: BoxProps) {
  const problem = problems[input.name];
  return (
    <Field invalid={!!problem}>
      <FieldLabel>{label}</FieldLabel>
      <Input autoComplete="off" {...input} />
      {help && <FieldDescription>{help}</FieldDescription>}
      {problem && <FieldError match>{problem}</FieldError>}
    </Field>
  );
}
