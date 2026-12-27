// A request's steps in order, each with a bar on one time scale: when it ran and for how long. Part of RequestPage.
import type { RequestDetails, RequestStep } from "../api";
import Icon from "../Icon";
import { PROVIDER_LABELS } from "../shared/providers";
import { formatTook } from "../shared/requestLooks";

const NAMES: Record<RequestStep["name"], string> = {
  key: "Key check",
  limits: "Limits",
  reserve: "Reserve money",
  try: "Provider",
  settle: "Settle cost",
};
// The order they come in, to say what a stopped request never reached.
const ORDER = ["key", "limits", "reserve", "try", "settle"] as const;

// Each row's icon, and the word a screen reader gets for it.
const STATES = {
  ok: ["Passed", <path d="M20 6 9 17l-5-5" />],
  bad: ["Failed", <path d="M18 6 6 18M6 6l12 12" />],
  run: ["Running", <path d="M12 6v6l4 2M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0" />],
  wait: ["Waited", <path d="M12 6v6l4 2M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0" />],
  skip: ["Not reached", <path d="M5 12h14" />],
} as const;

interface Row {
  state: keyof typeof STATES;
  name: string;
  note?: string | null;
  from?: number; // when it began, in ms after the request arrived. No bar without it.
  ms?: number | null; // null: how long isn't known
}

export function RequestSteps({ request }: { request: RequestDetails }) {
  const { steps, parts, status } = request;
  if (!steps.length) {
    return (
      <div className="card section">
        <div className="card-h">
          <h2>Steps</h2>
        </div>
        <p className="card-b faint">
          This request is from before the gateway saved its steps.
          {parts.length > 0 && " Its tries are under Tokens and cost."}
        </p>
      </div>
    );
  }

  const rows = rowsOf(request);
  // The scale of the bars: up to the last thing that ended.
  const total = Math.max(1, request.took_ms ?? 0, ...rows.map((row) => (row.from ?? 0) + (row.ms ?? 0)));
  return (
    <div className="card section">
      <div className="card-h">
        <h2>Steps</h2>
        <span className="faint">{status === "started" ? "Still running" : `Out of ${duration(total)}`}</span>
      </div>
      <ol className="inner steps" aria-label="Steps">
        {rows.map((row, index) => (
          <Step key={index} row={row} total={total} />
        ))}
      </ol>
    </div>
  );
}

function Step({ row: { state, name, note, from, ms }, total }: { row: Row; total: number }) {
  const [word, shape] = STATES[state];
  // At most 99%, so that the shortest bar at the very end stays inside. A running one reaches the end, and is long
  // enough to be seen.
  const left = from === undefined ? 0 : Math.min((from / total) * 100, state === "run" ? 90 : 99);
  const width = state === "run" ? 100 - left : ((ms ?? 0) / total) * 100;
  return (
    <li className={state}>
      <Icon>{shape}</Icon>
      <span className="what">
        <span data-slot="visually-hidden">{word}: </span>
        <span>{name}</span>
        {note && <span className="note">{note}</span>}
      </span>
      <span className="track" aria-hidden="true">
        {from !== undefined && <i style={{ left: `${left}%`, width: `${width}%` }} />}
      </span>
      <span className="ms">{ms === undefined ? "" : duration(ms)}</span>
    </li>
  );
}

/** Most checks take less than a millisecond. */
const duration = (ms: number | null) => (ms === 0 ? "<1 ms" : formatTook(ms));

function rowsOf({ app, sent_at, status, took_ms, steps }: RequestDetails): Row[] {
  const arrived = Date.parse(sent_at);
  const after = (step: RequestStep) => Date.parse(step.started_at) - arrived;
  const rows: Row[] = [{ state: "ok", name: "Received", note: `from ${app?.name ?? "an unknown app"}` }];

  steps.forEach((step, index) => {
    rows.push(rowOf(step, after(step)));
    // The same provider again: the gateway waited a moment first, up to the next step.
    const nextTry = steps.slice(index + 1).find((later) => later.kind === "try");
    if (step.kind === "try" && step.ms !== null && nextTry?.provider === step.provider) {
      const from = after(step) + step.ms;
      const ms = Math.max(0, after(steps[index + 1]) - from);
      rows.push({ state: "wait", name: "Wait before trying again", from, ms });
    }
  });

  const last = steps[steps.length - 1];
  if (status === "refused" || (last.kind === "check" && !last.passed)) {
    for (const name of ORDER.slice(ORDER.indexOf(last.name) + 1)) {
      rows.push({ state: "skip", name: NAMES[name], note: "not reached" });
    }
  }

  if (status === "done") {
    rows.push({ state: "ok", name: "Reply", note: `sent after ${duration(took_ms)}` });
  } else if (status === "started") {
    rows.push({ state: "run", name: "Reply", note: "not there yet" });
  } else {
    rows.push({ state: "bad", name: "Reply", note: "no reply" });
  }
  return rows;
}

function rowOf({ kind, name, provider, model, passed, why, ms }: RequestStep, from: number): Row {
  const state = passed === null ? "run" : passed ? "ok" : "bad";
  const label = provider && PROVIDER_LABELS[provider];
  if (kind === "check") {
    return { state, name: label ? `${NAMES[name]} · ${label}` : NAMES[name], note: why, from, ms };
  }
  const note = passed === null ? "waiting for the reply" : (why ?? "reply complete");
  return { state, name: model ? `${label} · ${model}` : `${label}`, note, from, ms };
}
