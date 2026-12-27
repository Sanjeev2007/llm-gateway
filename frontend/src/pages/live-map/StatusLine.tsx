// How things are, in one line above the Live map: "All fine", or what's wrong, the worst first. It's made from the
// bell's alerts, so it asks nothing itself, and a click opens the bell's panel.
import type { Alert, AlertList } from "../../api";
import { counted, formatCount } from "../../shared/formatCount";
import type { AlertsNow } from "../../shared/NotificationCenter";
import { PROVIDER_LABELS } from "../../shared/providers";

// What the line says of all alerts of one kind. A provider is named, as there are only three, and the rest counted.
type Says = (alerts: Alert[]) => string[];
const named =
  (what: string): Says =>
  (alerts) =>
    alerts.map((alert) => `${PROVIDER_LABELS[(alert as Alert & { kind: "provider_down" }).provider]} ${what}`);

// The worst first. Those in red stop or lose requests, the others are warnings.
const KINDS: { [Kind in Alert["kind"]]: { say: Says; isBad?: boolean } } = {
  provider_down: { say: named("is marked down"), isBad: true },
  provider_failing: { say: named("keeps failing"), isBad: true },
  app_limited: {
    say: ({ length }) => [`${counted(length, "app")} at ${length === 1 ? "its" : "their"} limit`],
    isBad: true,
  },
  low_budget: { say: ({ length }) => [counted(length, "low budget")] },
  top_ups_stopped: { say: ({ length }) => [`Top-ups stopped for ${counted(length, "budget")}`] },
  waiting: {
    // One alert, with how many.
    say: ([alert]) => {
      const { waiting } = alert as Alert & { kind: "waiting" };
      return [waiting === 1 ? "1 person is waiting" : `${formatCount(waiting)} people are waiting`];
    },
  },
};

function said({ alerts, more }: AlertList) {
  const kinds = Object.entries(KINDS)
    .map(([kind, how]) => ({ ...how, found: alerts.filter((alert) => alert.kind === kind) }))
    .filter(({ found }) => found.length);
  if (!kinds.length) return { words: "All fine", tone: "ok" };
  const words = kinds.flatMap(({ say, found }) => say(found));
  // The bell gets 50 at most.
  if (more) words.push(`and ${formatCount(more)} more`);
  return { words: words.join(" · "), tone: kinds[0].isBad ? "bad" : "warn" };
}

export function StatusLine({ alerts, onOpen }: { alerts?: AlertsNow; onOpen: () => void }) {
  const { words, tone } = alerts?.list
    ? said(alerts.list)
    : { words: alerts?.failed ? "Couldn't check how things are" : "Checking…", tone: "unknown" };

  return (
    <button type="button" className={`status-line ${tone}`} aria-haspopup="dialog" onClick={onOpen}>
      {words}
      {/* As in the bell's panel: what was heard last still shows. */}
      {alerts?.failed && alerts.list && <span className="faint">may be out of date</span>}
    </button>
  );
}
