// The notification center: a bell with the number of alerts, a panel that lists them, and a pop-up for a new one.
// An alert leaves by itself once it's fixed, so there's nothing here to clear one with.
import { createOverlays } from "@ui-sdk/react/overlays";
import { Popover, PopoverContent, PopoverTitle, PopoverTrigger } from "@ui-sdk/react/popover";
import { createToaster, Toast, ToastRegion, ToastTitle } from "@ui-sdk/react/toast";
import { useEffect, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { Link } from "react-router";
import { getAlerts, onChangeMade, type Alert, type AlertList } from "../api";
import Icon from "../Icon";
import { counted, formatCount } from "./formatCount";
import { formatMoney } from "./formatMoney";
import { LIMITS } from "./limits";
import { PROVIDER_LABELS } from "./providers";
import "./NotificationCenter.css";

const ASK_EVERY_MS = 30_000;
const MOST_POPPED = 3; // more new ones at once become one pop-up
const NARROW = 640; // below this width the panel has no room beside the bell, so it opens under it

interface Said {
  title: string;
  detail: string;
  to: string; // where it's fixed
}

// Each kind of alert: what happened, and where it's fixed.
const KINDS: { [Kind in Alert["kind"]]: (alert: Alert & { kind: Kind }) => Said } = {
  provider_down: ({ provider }) => ({
    title: `${PROVIDER_LABELS[provider]} is marked down`,
    detail: "Its outage switch is on.",
    to: "/providers",
  }),
  provider_failing: ({ provider }) => ({
    title: `${PROVIDER_LABELS[provider]} keeps failing`,
    detail: "Its 5 newest tries failed.",
    to: `/requests?search=Provider:${provider}`,
  }),
  app_limited: ({ app, limit }) => ({
    title: `${app.name} is at its limit`,
    detail: `Refused by its limit: ${LIMITS.find(([name]) => name === limit)![1].toLowerCase()}.`,
    to: `/apps/${app.id}?tab=settings#limits`,
  }),
  low_budget: ({ app, provider, left, alert_amount }) => ({
    title: `${app.name}: ${PROVIDER_LABELS[provider]} budget is low`,
    detail: `${formatMoney(left)} left, alert at ${formatMoney(alert_amount)}`,
    to: `/apps/${app.id}?tab=settings#budgets`,
  }),
  // Raising the amount doesn't start them again: the next request does.
  top_ups_stopped: ({ app, provider }) => ({
    title: `${app.name}: ${PROVIDER_LABELS[provider]} budget`,
    detail: "Top-ups stopped, unused for 3 months",
    to: `/apps/${app.id}?tab=settings#budgets`,
  }),
  waiting: ({ waiting }) => ({
    title: waiting === 1 ? "1 person is waiting" : `${formatCount(waiting)} people are waiting`,
    detail: "For your approval.",
    to: "/people",
  }),
};

function AlertLink({ alert, onFollow }: { alert: Alert; onFollow: () => void }) {
  const { title, detail, to } = (KINDS[alert.kind] as (alert: Alert) => Said)(alert);
  return (
    <Link className="alert-link" to={to} onClick={onFollow}>
      <b>{title}</b> <span>{detail}</span>
    </Link>
  );
}

// A waiting alert stays the same one while its number grows, so it's also new when more people wait than before.
const peopleIn = (alert: Alert) => (alert.kind === "waiting" ? alert.waiting : 0);

const totalOf = (list: AlertList) => list.alerts.length + list.more;

// What `next` has that `last` didn't. When some aren't listed, an alert also moves into the list as another leaves,
// so no more are new than the total grew by.
function newAlerts(next: AlertList, last: AlertList) {
  const before = new Map(last.alerts.map((alert) => [alert.key, peopleIn(alert)]));
  const fresh = next.alerts.filter((alert) => peopleIn(alert) > (before.get(alert.key) ?? -1));
  return next.more || last.more ? fresh.slice(0, Math.max(0, totalOf(next) - totalOf(last))) : fresh;
}

/** What the last ask found. `list` is the last one that came, and `failed` says that the newest ask didn't. */
export interface AlertsNow {
  list?: AlertList;
  failed: boolean;
}

type Toaster = ReturnType<typeof createToaster<ReactNode>>;

function popUpNew(toaster: Toaster, fresh: Alert[]) {
  if (fresh.length > MOST_POPPED) {
    toaster(`${formatCount(fresh.length)} new alerts`, { id: "new-alerts" });
    return;
  }
  // The newest pop-up goes on top, so the first of the list is added last.
  for (const alert of [...fresh].reverse()) {
    toaster(<AlertLink alert={alert} onFollow={() => toaster.dismiss(alert.key)} />, { id: alert.key });
  }
}

/**
 * What's wrong now: asked every 30 seconds while the tab is shown, when it's shown again, and after a change made
 * in it. A failed ask keeps the last answer. What the last answer didn't have pops up.
 */
function useAlerts(toaster: Toaster, onHeard: Dispatch<SetStateAction<AlertsNow | undefined>>) {
  const [popped, setPopped] = useState(false); // whether anything has popped up yet

  useEffect(() => {
    let asked = 0;
    let heard = 0; // the newest question that has been answered
    let left = false;
    // None before the first answer, so that nothing pops up after a login or a reload.
    let last: AlertList | undefined;

    async function ask() {
      const mine = ++asked;
      const next = await getAlerts().catch(() => undefined);
      if (left || mine < heard) {
        return;
      }
      heard = mine;
      onHeard((before) => ({ list: next ?? before?.list, failed: !next }));
      if (!next) {
        return;
      }
      const fresh = last ? newAlerts(next, last) : [];
      if (fresh.length) {
        setPopped(true);
        popUpNew(toaster, fresh);
      }
      last = next;
    }

    const askIfShown = () => {
      if (!document.hidden) {
        ask();
      }
    };
    askIfShown();
    const timer = setInterval(askIfShown, ASK_EVERY_MS);
    document.addEventListener("visibilitychange", askIfShown);
    onChangeMade(ask);
    return () => {
      left = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", askIfShown);
      onChangeMade(undefined);
      toaster.dismiss();
      onHeard(undefined); // or the next person would see them until their own come
    };
  }, [toaster, onHeard]);

  return popped;
}

interface CenterProps {
  // Both are the Shell's, because the Live map's status line says what the alerts are and opens the panel.
  alerts?: AlertsNow;
  onHeard: Dispatch<SetStateAction<AlertsNow | undefined>>;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function NotificationCenter({ alerts, onHeard, open, onOpenChange }: CenterProps) {
  // A toaster of its own, so that alerts and "saved" messages don't replace each other. Its own overlays too, or the
  // pop-ups would show where those do, until the region below is on the page.
  const [toaster] = useState(() => createToaster<ReactNode>({ overlays: createOverlays() }));
  const popped = useAlerts(toaster, onHeard);
  const answer = alerts?.list;
  const failed = alerts?.failed;
  const total = answer ? totalOf(answer) : 0;

  return (
    <>
      <Popover open={open} onOpenChange={onOpenChange}>
        <PopoverTrigger
          className="bell"
          aria-label={total ? `Notifications, ${counted(total, "alert")}` : "Notifications"}
        >
          <Icon>
            <path d="M10.268 21a2 2 0 0 0 3.464 0" />
            <path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326" />
          </Icon>
          {total > 0 && (
            <span className="bell-count" aria-hidden="true">
              {total > 99 ? "99+" : total}
            </span>
          )}
        </PopoverTrigger>
        {/* In the body, here and for the pop-ups: the side bar is drawn bigger than the pages. */}
        <PopoverContent
          className="notifications"
          container={document.body}
          side={window.innerWidth < NARROW ? "bottom" : "right"}
          sideOffset={12} // or it covers the bell's number
          align="start"
        >
          <PopoverTitle>Notifications</PopoverTitle>
          {failed && (
            <p className="muted">
              {answer ? "Couldn't check for new alerts. This may be out of date." : "Couldn't load the alerts."}
            </p>
          )}
          {!answer && !failed && <p className="muted">Loading…</p>}
          {answer && total === 0 && <p className="muted">All fine</p>}
          {total > 0 && (
            <ul>
              {answer!.alerts.map((alert) => (
                <li key={alert.key}>
                  <AlertLink alert={alert} onFollow={() => onOpenChange(false)} />
                </li>
              ))}
            </ul>
          )}
          {!!answer?.more && <p className="muted">and {formatCount(answer.more)} more</p>}
        </PopoverContent>
      </Popover>
      {/* Only from the first pop-up on: it brings the screen reader's two regions, which nothing needs before. */}
      {popped && (
        <ToastRegion
          toaster={toaster}
          container={document.body}
          side="top"
          align="end"
          aria-label="New alerts"
          className="alert-pops"
        >
          {() => (
            <Toast>
              <ToastTitle />
            </Toast>
          )}
        </ToastRegion>
      )}
    </>
  );
}
