// Task 94: the status line above the Live map, and the headroom of the apps' limits under it.
import { act, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Alert } from "../../api";
import {
  ADMIN,
  answer,
  callsTo,
  fakeTimersForEachTest,
  gateway,
  open,
  pass,
  pickFrom,
  unreachable,
  type Reply,
} from "../../test-gateway";

fakeTimersForEachTest();

const HEADROOM = "/api/live-map/headroom";
const survey = { id: 1, name: "Survey chat" };
const low = (id: number): Alert => ({
  key: `low_budget:${id}:openai`,
  kind: "low_budget",
  app: survey,
  provider: "openai",
  left: "0.10",
  alert_amount: "1.00",
});
const down: Alert = { key: "provider_down:openai", kind: "provider_down", provider: "openai" };
const failing: Alert = { key: "provider_failing:anthropic", kind: "provider_failing", provider: "anthropic" };
const stopped: Alert = { key: "top_ups_stopped:1:openai", kind: "top_ups_stopped", app: survey, provider: "openai" };
const limited: Alert = { key: "app_limited:1", kind: "app_limited", app: survey, limit: "requests_per_minute" };

const alerts = (list: Alert[], more = 0) => answer({ alerts: list, more });
const headroom = (...apps: [string, number, number][]) =>
  answer({ apps: apps.map(([name, requests, limit], i) => ({ id: i + 1, name, requests, limit })) });

// A map with one app, as without any there's only the box that says how to add one.
const MAP = "/api/live-map?measure=budget&timeframe=3-days";
const oneApp = answer({
  price_list: "real",
  tiles: { requests_per_minute: null, answered: null, reply_time: null, spent: { amount: "0.00", budget: "0.00" } },
  apps: [{ id: 1, name: "Survey chat", requests: 0, refused: 0, failed: 0, blocked: null, amount: "0.00" }],
  more_blocked: 0,
  other_apps: [],
  other_apps_amount: "0.00",
  gateway: { running: 0, requests: 0, refused: 0, unknown_key: 0, amount: "0.00" },
  providers: [],
});

async function openMap(replies: Record<string, Reply[]> = {}) {
  const fetch = gateway({ "/api/me": [answer(ADMIN)], [MAP]: [oneApp], ...replies });
  await open();
  return fetch;
}

const line = () => document.querySelector<HTMLButtonElement>(".status-line")!;
const card = () => screen.getByRole("heading", { name: "Limit headroom" }).closest("section")!;
const bars = () =>
  within(card())
    .queryAllByRole("listitem")
    .map((row) => [row.textContent, row.querySelector("i")!.style.width]);

describe("the Live map's status line", () => {
  it("says that all is fine when there's no alert", async () => {
    await openMap();
    expect(line().textContent).toBe("All fine");
    expect(line().className).toContain("ok");
  });

  it("says a provider that's marked down and a low budget, the worst first", async () => {
    await openMap({ "/api/alerts": [alerts([low(1), down])] });
    expect(line().textContent).toBe("OpenAI is marked down · 1 low budget");
    expect(line().className).toContain("bad");
  });

  it("names providers and counts the rest", async () => {
    const list = [down, failing, limited, low(1), low(2), stopped, { key: "waiting", kind: "waiting", waiting: 2 }];
    await openMap({ "/api/alerts": [alerts(list as Alert[], 12)] });
    expect(line().textContent).toBe(
      "OpenAI is marked down · Anthropic keeps failing · 1 app at its limit · 2 low budgets · " +
        "Top-ups stopped for 1 budget · 2 people are waiting · and 12 more"
    );
  });

  it("is a warning when only budgets are wrong", async () => {
    await openMap({ "/api/alerts": [alerts([low(1)])] });
    expect(line().className).toContain("warn");
  });

  it("asks nothing itself, and follows the bell's next answer", async () => {
    const fetch = await openMap({ "/api/alerts": [alerts([]), alerts([down])] });
    expect(callsTo(fetch, "/api/alerts")).toHaveLength(1);
    await pass(30_000);
    expect(line().textContent).toBe("OpenAI is marked down");
    expect(callsTo(fetch, "/api/alerts")).toHaveLength(2);
  });

  it("opens the bell's panel on a click", async () => {
    await openMap({ "/api/alerts": [alerts([down])] });
    expect(screen.queryByRole("dialog")).toBeNull();
    await act(async () => line().click());
    await pass(500);
    const panel = screen.getByRole("dialog");
    expect(within(panel).getByRole("link", { name: /OpenAI is marked down/ })).toBeTruthy();
  });

  it("says when it couldn't check, and keeps what it heard last", async () => {
    await openMap({ "/api/alerts": [unreachable] });
    expect(line().textContent).toBe("Couldn't check how things are");
  });

  it("marks an old answer as maybe out of date", async () => {
    await openMap({ "/api/alerts": [alerts([down]), unreachable] });
    await pass(30_000);
    expect(line().textContent).toBe("OpenAI is marked downmay be out of date");
  });
});

describe("the Live map's limit headroom", () => {
  it("draws a half-full bar for 30 of 60", async () => {
    await openMap({ [HEADROOM]: [headroom(["Survey chat", 30, 60])] });
    expect(bars()).toEqual([["Survey chat30 of 60", "50%"]]);
    expect(within(card()).getByRole("link", { name: "Survey chat" }).getAttribute("href")).toBe(
      "/apps/1?tab=settings#limits"
    );
  });

  it("marks one that's nearly full, and never draws past the end", async () => {
    await openMap({ [HEADROOM]: [headroom(["Full", 8, 4], ["Busy", 57, 60], ["Calm", 56, 60])] });
    expect(bars()[0][1]).toBe("100%");
    const marked = [...card().querySelectorAll(".nearly")].map((numbers) => numbers.textContent);
    expect(marked).toEqual(["8 of 4", "57 of 60"]);
  });

  it("says so when no app sent anything", async () => {
    await openMap();
    expect(card().textContent).toContain("No app has sent a request in the last minute.");
  });

  it("is asked every 3 seconds, and a failed ask keeps the bars and says that they're old", async () => {
    const answered = headroom(["Survey chat", 30, 60]);
    const fetch = await openMap({ [HEADROOM]: [answered, unreachable, answered] });
    expect(card().textContent).not.toContain("may be out of date");
    await pass(3_000);
    expect(callsTo(fetch, HEADROOM)).toHaveLength(2);
    expect(bars()).toEqual([["Survey chat30 of 60", "50%"]]);
    expect(card().textContent).toContain("may be out of date");
    await pass(3_000);
    expect(card().textContent).not.toContain("may be out of date");
  });

  it("is there with a provider picked, and asked the same way", async () => {
    const fetch = await openMap({
      [HEADROOM]: [headroom(["Survey chat", 30, 60])],
      [`${MAP}&provider=openai`]: [oneApp],
    });
    await pickFrom("Provider", "OpenAI");
    await pass(3_000);
    expect(bars()).toEqual([["Survey chat30 of 60", "50%"]]);
    const asked = fetch.mock.calls.map(([path]) => String(path)).filter((path) => path.startsWith(HEADROOM));
    expect(new Set(asked)).toEqual(new Set([HEADROOM]));
  });

  it("isn't asked while the tab is hidden", async () => {
    const fetch = await openMap();
    Object.defineProperty(document, "hidden", { configurable: true, value: true });
    await pass(9_000);
    expect(callsTo(fetch, HEADROOM)).toHaveLength(1);
    Object.defineProperty(document, "hidden", { configurable: true, value: false });
    await act(async () => void document.dispatchEvent(new Event("visibilitychange")));
    expect(callsTo(fetch, HEADROOM)).toHaveLength(2);
  });
});
