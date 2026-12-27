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
// The gateway waits half a second before it tries a provider again. A little less, for rounding.
const WAITED_MS = 450;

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
  // The scale of the bars: up to the last thing that ended, or to now while the request runs.
  const soFar = status === "started" ? Date.now() - Date.parse(request.sent_at) : 0;
  const total = Math.max(1, soFar, request.took_ms ?? 0, ...rows.map((row) => (row.from ?? 0) + (row.ms ?? 0)));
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
  // A bar stays inside its track, also when the clock jumped. At most 99%, so that the shortest one at the very end
  // is still seen. A running one reaches the end, and is long enough to be seen.
  const inside = (share: number, most: number) => Math.max(0, Math.min(share * 100, most));
  const left = inside((from ?? 0) / total, state === "run" ? 90 : 99);
  const width = state === "run" ? 100 - left : inside((ms ?? 0) / total, 100 - left);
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

function rowsOf({ app, sent_at, status, reason, reply, took_ms, steps }: RequestDetails): Row[] {
  const arrived = Date.parse(sent_at);
  const after = (step: RequestStep) => Date.parse(step.started_at) - arrived;
  const rows: Row[] = [{ state: "ok", name: "Received", note: `from ${app?.name ?? "an unknown app"}` }];

  steps.forEach((step, index) => {
    rows.push(rowOf(step, after(step)));
    // A failed try is settled at once, unless the gateway waited to try that provider again. It may not have, after
    // the wait: the provider was marked down meanwhile, or there was no money left.
    const next = steps[index + 1];
    if (step.kind === "try" && step.passed === false && step.ms !== null && next) {
      const from = after(step) + step.ms;
      const ms = after(next) - from;
      if (ms >= WAITED_MS) rows.push({ state: "wait", name: "Wait before trying again", from, ms });
    }
  });

  const last = steps[steps.length - 1];
  // Stopped: refused, or ended at something that failed, such as a try that a crash cut off.
  if (status === "refused" || last.passed === false) {
    for (const name of ORDER.slice(ORDER.indexOf(last.name) + 1)) {
      rows.push({ state: "skip", name: NAMES[name], note: "not reached" });
    }
  }

  if (status === "done") {
    rows.push({ state: "ok", name: "Reply", note: `sent after ${duration(took_ms)}` });
  } else if (status === "started") {
    rows.push({ state: "run", name: "Reply", note: "not there yet" });
  } else {
    // A refusal with no failed check, such as a bad request, has no other row that says why.
    const unsaid = status === "refused" && steps.every((step) => step.passed !== false);
    // A streamed reply that broke off is saved as far as it got.
    const noReply = reply ? "only part of it" : "no reply";
    rows.push({ state: "bad", name: "Reply", note: unsaid ? `no reply: ${reason}` : noReply });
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
