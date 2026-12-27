import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  checkAppName,
  checkDeveloperEmail,
  getApps,
  getPeople,
  markProviderDown,
  searchKeys,
  type Alert,
} from "../api";
import {
  ADMIN,
  answer,
  callsTo,
  done,
  fakeTimersForEachTest,
  followInMenu,
  gateway,
  held,
  heading,
  loggedOut,
  open,
  pass,
  popUps,
  press,
  setHidden,
  type,
  unreachable,
  type Reply,
} from "../test-gateway";

fakeTimersForEachTest();

const low: Alert = {
  key: "low_budget:1:openai",
  kind: "low_budget",
  app: { id: 1, name: "Survey chat" },
  provider: "openai",
  left: "0.0042",
  alert_amount: "1.00",
};
const stopped: Alert = {
  key: "top_ups_stopped:2:anthropic",
  kind: "top_ups_stopped",
  app: { id: 2, name: "Old pilot" },
  provider: "anthropic",
};
const down: Alert = { key: "provider_down:openai", kind: "provider_down", provider: "openai" };
const failing: Alert = { key: "provider_failing:northwind", kind: "provider_failing", provider: "northwind" };
const limited: Alert = {
  key: "app_limited:3",
  kind: "app_limited",
  app: { id: 3, name: "Flood" },
  limit: "tokens_per_minute",
};
const waiting = (count: number): Alert => ({ key: "waiting", kind: "waiting", waiting: count });
const lowOf = (id: number): Alert => ({ ...low, key: `low_budget:${id}:openai`, app: { id, name: `App ${id}` } });

const alerts = (list: Alert[], more = 0) => answer({ alerts: list, more });

// Opens the Apps page, where the gateway answers the alerts with each reply in turn.
async function openWith(...replies: Reply[]) {
  const fetch = gateway({
    "/api/me": [answer(ADMIN)],
    "/api/apps": [answer({ price_list: "real", apps: [], more: false })],
    "/api/alerts": replies,
  });
  await open("/apps");
  return fetch;
}

// The next ask, 30 seconds on, and the moment a pop-up takes to show.
const askAgain = () => pass(30_000);
const asked = (fetch: ReturnType<typeof gateway>) => callsTo(fetch, "/api/alerts").length;

const bell = () => screen.getByRole("button", { name: /^Notifications/ });
const panel = () => screen.queryByRole("dialog", { name: "Notifications" });
const rows = () => within(panel()!).queryAllByRole("link").map((link) => link.textContent);
const popped = () => [...document.querySelectorAll('.alert-pops [data-slot="toast"]')].map((pop) => pop.textContent);

async function openPanel() {
  fireEvent.click(bell());
  await pass(50);
}

describe("the bell", () => {
  it("shows how many alerts there are, also those beyond the list", async () => {
    await openWith(alerts([low, stopped], 12));

    expect(bell()).toHaveAccessibleName("Notifications, 14 alerts");
    expect(bell()).toHaveTextContent("14");
  });

  it("shows 99+ over 99", async () => {
    await openWith(alerts([low], 99));

    expect(bell()).toHaveTextContent("99+");
    expect(bell()).toHaveAccessibleName("Notifications, 100 alerts");
  });

  it("has no number with nothing wrong, and the panel says all is fine", async () => {
    await openWith(alerts([]));

    expect(bell()).toHaveTextContent("");
    await openPanel();
    expect(panel()).toHaveTextContent("All fine");
  });
});

describe("the panel", () => {
  it("says what happened and links to where it's fixed, for each kind, in the gateway's order", async () => {
    await openWith(alerts([down, failing, limited, low, stopped, waiting(2)], 12));

    await openPanel();

    const links = within(panel()!).getAllByRole("link");
    expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
      ["OpenAI is marked down Its outage switch is on.", "/providers"],
      ["Northwind AI keeps failing Its 5 newest tries failed.", "/requests?search=Provider:northwind"],
      ["Flood is at its limit Refused by its limit: tokens per minute.", "/apps/3?tab=settings#limits"],
      ["Survey chat: OpenAI budget is low $0.0042 left, alert at $1.00", "/apps/1?tab=settings#budgets"],
      ["Old pilot: Anthropic budget Top-ups stopped, unused for 3 months", "/apps/2?tab=settings#budgets"],
      ["2 people are waiting For your approval.", "/people"],
    ]);
    expect(panel()).toHaveTextContent("and 12 more");
  });

  it("closes on Escape, and the focus is back on the bell", async () => {
    await openWith(alerts([low]));
    act(() => bell().focus());
    await openPanel();
    expect(panel()).toContainElement(document.activeElement as HTMLElement);

    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    await pass(500);

    expect(panel()).not.toBeInTheDocument();
    expect(bell()).toHaveFocus();
  });

  it("closes on a press outside", async () => {
    await openWith(alerts([low]));
    await openPanel();

    fireEvent.pointerDown(document.body);
    fireEvent.pointerUp(document.body);
    fireEvent.click(document.body);
    await pass(500);

    expect(panel()).not.toBeInTheDocument();
  });

  it("closes when a link is followed", async () => {
    await openWith(alerts([down]));
    await openPanel();

    fireEvent.click(within(panel()!).getByRole("link"));
    await pass(500);

    expect(window.location.pathname).toBe("/providers");
    expect(panel()).not.toBeInTheDocument();
  });

  it("keeps the last list when an ask fails, says so only there, and recovers", async () => {
    await openWith(alerts([low]), unreachable, alerts([low]));

    await askAgain();

    expect(bell()).toHaveAccessibleName("Notifications, 1 alert");
    expect(popped()).toEqual([]);
    expect(document.querySelector('[data-slot="toast"]')).not.toBeInTheDocument();
    await openPanel();
    expect(panel()).toHaveTextContent("Couldn't check for new alerts");
    expect(rows()).toHaveLength(1);

    await askAgain();

    expect(panel()).not.toHaveTextContent("Couldn't check");
  });

  it("says when the alerts were never loaded, and nothing pops up when they are", async () => {
    await openWith(unreachable, alerts([low]));
    await openPanel();
    expect(panel()).toHaveTextContent("Couldn't load the alerts.");
    expect(panel()).not.toHaveTextContent("All fine");

    await askAgain();

    expect(rows()).toHaveLength(1);
    expect(popped()).toEqual([]);
  });
});

describe("a new alert", () => {
  it("doesn't pop up at the first answer after a login or a reload", async () => {
    await openWith(alerts([low, stopped]));
    await pass(200);

    expect(popped()).toEqual([]);
  });

  it("pops up once, for 5 seconds, and is then in the panel only", async () => {
    await openWith(alerts([]), alerts([low]));
    const focused = document.activeElement;

    await askAgain();

    expect(popped()).toEqual(["Survey chat: OpenAI budget is low $0.0042 left, alert at $1.00"]);
    expect(screen.getByRole("region", { name: "New alerts" })).toHaveTextContent("Survey chat");
    expect(document.activeElement).toBe(focused);
    // For a screen reader, and not over what it's saying.
    await pass(300);
    expect(document.querySelector('[data-ui-sdk-announcer][aria-live="polite"]')).toHaveTextContent("Survey chat");

    await pass(6000);
    expect(popped()).toEqual([]);
    await askAgain();
    expect(popped()).toEqual([]);
    await openPanel();
    expect(rows()).toHaveLength(1);
  });

  it("stays while the pointer is on it", async () => {
    await openWith(alerts([]), alerts([low]));
    await askAgain();

    fireEvent.pointerEnter(screen.getByRole("region", { name: "New alerts" }), { pointerType: "mouse" });
    await pass(20_000);

    expect(popped()).toHaveLength(1);
  });

  it("stays while the keyboard is on it", async () => {
    await openWith(alerts([]), alerts([low]));
    await askAgain();

    fireEvent.keyDown(document.body, { key: "Tab" });
    act(() => within(screen.getByRole("region", { name: "New alerts" })).getByRole("link").focus());
    await pass(20_000);

    expect(popped()).toHaveLength(1);
  });

  it("links to where it's fixed, and goes when followed", async () => {
    await openWith(alerts([]), alerts([down]));
    await askAgain();

    fireEvent.click(within(screen.getByRole("region", { name: "New alerts" })).getByRole("link"));
    await pass(500);

    expect(window.location.pathname).toBe("/providers");
    expect(popped()).toEqual([]);
  });

  it("pops up by itself when there are three, the first of the list on top", async () => {
    await openWith(alerts([]), alerts([lowOf(1), lowOf(2), lowOf(3)]));

    await askAgain();

    expect(popped().map((text) => text!.split(":")[0])).toEqual(["App 1", "App 2", "App 3"]);
  });

  it("becomes one with the others when there are more than three", async () => {
    await openWith(alerts([]), alerts([1, 2, 3, 4, 5, 6, 7].map(lowOf)));

    await askAgain();

    expect(popped()).toEqual(["7 new alerts"]);
  });

  it("pops up again when more people wait, and not when fewer do", async () => {
    await openWith(alerts([waiting(1)]), alerts([waiting(2)]), alerts([waiting(1)]));

    await askAgain();
    expect(popped()).toEqual(["2 people are waiting For your approval."]);

    await pass(6000);
    await askAgain();
    expect(popped()).toEqual([]);
    expect(bell()).toHaveAccessibleName("Notifications, 1 alert");
  });

  it("isn't one that only moved into the 50 listed as another left", async () => {
    const listed = (first: number) => Array.from({ length: 50 }, (_, at) => lowOf(first + at));
    await openWith(
      alerts(listed(1), 2),
      // Alert 1 is fixed: the 51st moves into the list.
      alerts(listed(2), 1),
      // A provider goes down, ahead of the budgets, and another budget is fixed: nothing more than before.
      alerts([down, ...listed(3).slice(0, 49)], 1),
      // One more than before, and it's the only one that pops up, though another has moved back into the list.
      alerts([failing, down, ...listed(4).slice(0, 48)], 2)
    );

    await askAgain();
    expect(popped()).toEqual([]);
    await askAgain();
    expect(popped()).toEqual([]);
    await askAgain();
    expect(popped()).toEqual(["Northwind AI keeps failing Its 5 newest tries failed."]);
  });

  it("pops up as before when all are listed, also one that replaced another", async () => {
    await openWith(alerts([low]), alerts([down]));

    await askAgain();

    expect(popped()).toEqual(["OpenAI is marked down Its outage switch is on."]);
  });

  it("leaves beside a 'saved' message, neither replacing the other", async () => {
    await openWith(alerts([]), alerts([low]));
    await askAgain();
    const { popUp } = await import("./PopUp");

    act(() => popUp("Saved"));
    await pass(200);

    expect(popped()).toHaveLength(1);
    expect(popUps()).toHaveTextContent("Saved");
  });
});

describe("the sound of a new alert", () => {
  const notes: number[] = []; // the pitch of each note that was started
  let contexts = 0;
  let allowed: boolean; // whether the browser lets the page play
  let state: AudioContextState;

  class FakeAudioContext {
    currentTime = 0;
    destination = {};
    constructor() {
      contexts += 1;
    }
    get state() {
      return state;
    }
    resume() {
      if (!allowed) {
        return Promise.reject(new DOMException("not allowed", "NotAllowedError"));
      }
      state = "running";
      return Promise.resolve();
    }
    createGain() {
      return { gain: { setValueAtTime() {}, linearRampToValueAtTime() {} }, connect() {} };
    }
    createOscillator() {
      const frequency = { value: 0 };
      return { frequency, connect: (next: unknown) => next, start: () => notes.push(frequency.value), stop() {} };
    }
  }
  const ONE_SOUND = [660, 880];
  const click = () => fireEvent.click(document.body);

  beforeEach(() => {
    notes.length = 0;
    allowed = true;
    state = "suspended";
    vi.stubGlobal("AudioContext", FakeAudioContext);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  // First of these tests: no audio context has been made yet.
  it("is quiet until somebody clicks or types on the page, and doesn't play late", async () => {
    await openWith(alerts([]), alerts([low]), alerts([low, down]));

    await askAgain();
    expect(popped()).toHaveLength(1);
    expect([contexts, notes]).toEqual([0, []]);

    fireEvent.keyDown(document.body, { key: "Tab" });
    await pass(200);
    expect(notes).toEqual([]);
    await askAgain();

    expect(notes).toEqual(ONE_SOUND);
  });

  it("plays once for one new alert, and again for the next, with the same audio context", async () => {
    await openWith(alerts([]), alerts([low]), alerts([low, down]));
    click();

    await askAgain();
    expect(notes).toEqual(ONE_SOUND);
    await askAgain();

    expect(notes).toEqual([...ONE_SOUND, ...ONE_SOUND]);
    expect(contexts).toBe(1);
  });

  it.each([3, 7])("plays once for %i alerts that come together", async (count) => {
    await openWith(alerts([]), alerts([1, 2, 3, 4, 5, 6, 7].slice(0, count).map(lowOf)));
    click();

    await askAgain();

    expect(notes).toEqual(ONE_SOUND);
  });

  it("is quiet at the first answer, and when nothing is new", async () => {
    await openWith(alerts([low, down]), alerts([low, down]), alerts([low]));
    click();

    await askAgain();
    await askAgain();

    expect(notes).toEqual([]);
  });

  it("leaves only the pop-up when the browser refuses", async () => {
    allowed = false;
    await openWith(alerts([]), alerts([low]));
    click();

    await askAgain();

    expect(popped()).toHaveLength(1);
    expect(notes).toEqual([]);
  });
});

describe("when the alerts are asked", () => {
  it("asks every 30 seconds, and drops an alert that's fixed", async () => {
    const fetch = await openWith(alerts([low]), alerts([]));
    expect(asked(fetch)).toBe(1);

    await askAgain();

    expect(asked(fetch)).toBe(2);
    expect(bell()).toHaveAccessibleName("Notifications");
  });

  it("asks right after a change made in this tab, not after a read or a refused change", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer({ price_list: "real", apps: [], more: false })],
      "/api/people": [answer({})],
      "/api/alerts": [alerts([]), alerts([down])],
      "POST /api/providers/openai/down": [unreachable, done],
    });
    await open("/apps");

    await act(() => getPeople());
    await act(() => markProviderDown("openai").catch(() => {}));
    await pass();
    expect(asked(fetch)).toBe(1);

    await act(() => markProviderDown("openai"));
    await pass(200);

    expect(asked(fetch)).toBe(2);
    expect(popped()).toEqual(["OpenAI is marked down Its outage switch is on."]);
  });

  it("doesn't ask after what only reads, though it's sent", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer({ price_list: "real", apps: [], more: false })],
      "/api/apps/search": [answer({})],
      "/api/keys/search": [answer({})],
      "/api/apps/check-name": [answer({ problem: null })],
      "/api/developers/1/check-email": [answer({ problem: null })],
    });
    await open("/apps");

    await act(() => getApps("survey"));
    await act(() => searchKeys("gw_8f3k"));
    await act(() => checkAppName("Survey chat", null));
    await act(() => checkDeveloperEmail(1, "sam@example.com"));
    await pass();

    expect(asked(fetch)).toBe(1);
  });

  it("doesn't ask in a hidden tab, and asks as soon as it's shown again", async () => {
    const fetch = await openWith(alerts([]));

    await setHidden(true);
    await pass(120_000);
    expect(asked(fetch)).toBe(1);

    await setHidden(false);
    expect(asked(fetch)).toBe(2);
  });

  it("isn't overwritten by an older answer that comes later, or by an older failure", async () => {
    const [older, failed] = [held(), held()];
    await openWith(alerts([low]), older.reply, failed.reply, alerts([down, stopped]));
    await askAgain();
    await askAgain();
    await askAgain();

    await older.release(alerts([]));
    await failed.release(() => new Response("", { status: 502 }));
    await pass(200);

    expect(bell()).toHaveAccessibleName("Notifications, 2 alerts");
    await openPanel();
    expect(panel()).not.toHaveTextContent("Couldn't");
  });

  it("goes to Login when the login has ended", async () => {
    await openWith(alerts([low]), loggedOut);

    await askAgain();

    expect(heading("Log in")).toBeInTheDocument();
  });

  it("stops asking after logging out, and takes the pop-ups with it", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer({ price_list: "real", apps: [], more: false })],
      "/api/alerts": [alerts([]), alerts([low])],
      "/api/logout": [done],
    });
    await open("/apps");
    await askAgain();

    await press("Log out");
    await pass(120_000);

    expect(asked(fetch)).toBe(2);
    expect(popped()).toEqual([]);
  });
});

describe("another person", () => {
  const MARIA = { ...ADMIN, username: "maria" };

  it("starts fresh after a login in another tab: nothing of theirs is new", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN), answer(MARIA)],
      "/api/apps": [answer({ price_list: "real", apps: [], more: false })],
      "/api/alerts": [alerts([]), alerts([low, down])],
    });
    await open("/apps");

    // The next page change finds out who's logged in now.
    await followInMenu("Providers");
    await pass(200);

    expect(asked(fetch)).toBe(2);
    expect(bell()).toHaveAccessibleName("Notifications, 2 alerts");
    expect(popped()).toEqual([]);
  });

  it("sees nothing pop up when they log in after a logout", async () => {
    gateway({
      "/api/me": [answer(ADMIN), answer(MARIA)],
      "/api/apps": [answer({ price_list: "real", apps: [], more: false })],
      "/api/alerts": [alerts([low]), alerts([low, down])],
      "/api/logout": [done],
      "/api/login": [answer(MARIA)],
    });
    await open("/apps");
    await press("Log out");

    type("Username", "maria");
    type("Password", "a-password-for-tests");
    await press("Log in");
    await pass(200);

    expect(bell()).toHaveAccessibleName("Notifications, 2 alerts");
    expect(popped()).toEqual([]);
  });
});
