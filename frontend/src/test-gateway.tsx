// A stand-in gateway and the steps of using the app, for tests that render all of it.
// The tests use fake timers, so `pass` is what lets answers arrive.
import { toast } from "@ui-sdk/react/toast";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";
import type { UsageTotals } from "./api";
import App from "./App";

export type Reply = () => Response | Promise<Response>;

// What "who am I" answers for an admin and for a viewer.
export const ADMIN = { username: "asha", role: "admin", status: "approved", company_name: "Veridian Insights" };
export const VIEWER = { ...ADMIN, role: "viewer" };

export function refused(status: number, type: string, message: string) {
  return () => Response.json({ error: { type, message } }, { status });
}
export const answer = (body: object) => () => Response.json(body);
export const done = () => new Response(null, { status: 204 });
export const unreachable = () => Promise.reject(new TypeError("Failed to fetch"));
export const notLoggedIn = refused(401, "not_logged_in", "not logged in");
export const loggedOut = refused(401, "logged_out", "You've been logged out");

// What the usage pages' tests are answered with, added up.
export const USAGE_TOTAL: UsageTotals = {
  requests: 648,
  done: 551,
  refused: 62,
  failed: 35,
  tokens_in: 9947,
  tokens_out: 7192,
  real_cost: "0.0039",
  demo_cost: "1.9358",
  median_ms: 2070,
  p95_ms: 3860,
};

const UP = { openai: "up", anthropic: "up", northwind: "up" };
const NOTHING_NEW = answer({ last: 0, awaited: [], requests: [], blocked: [], providers: UP });

const LANDING_PAGE: Record<string, Reply[]> = {
  "/api/people/waiting": [answer({ waiting: 0 })],
  "/api/alerts": [answer({ alerts: [], more: 0 })],
  "/api/models": [
    answer({
      models: [
        { name: "gpt-6-luna", provider: "openai" },
        { name: "claude-haiku-5-5", provider: "anthropic" },
        { name: "northwind-1", provider: "northwind" },
      ],
      default: "gpt-6-luna",
    }),
  ],
  "/api/usage/budgets?show=12": [answer({ budgets: [], more: false })],
  "/api/providers": [answer({ providers: [] })],
  "/api/live-map/headroom": [answer({ apps: [] })],
  "/api/live-map/news": [NOTHING_NEW],
  "/api/live-map/news?after=0": [NOTHING_NEW],
  "/api/live-map?measure=budget&timeframe=3-days": [
    answer({
      price_list: "real",
      tiles: { requests_per_minute: null, answered: null, reply_time: null, spent: { amount: "0.00", budget: "0.00" } },
      apps: [],
      other_apps: [],
      gateway: { running: 0, requests: 0, refused: 0, unknown_key: 0 },
      providers: [],
    }),
  ],
};

// Each address answers with its replies in turn, then repeats the last one. An address written with its
// method, like "POST /api/apps", has replies of its own. What the landing page, an admin's menu and the Usage
// page's budgets ask for has an answer by itself.
export function gateway(replies: Record<string, Reply[]>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (path, init) => {
    const queue = replies[`${init?.method} ${path}`] ?? replies[String(path)] ?? LANDING_PAGE[String(path)];
    return (queue.length > 1 ? queue.shift()! : queue[0])();
  });
}

export const callsTo = (fetch: ReturnType<typeof gateway>, path: string) =>
  fetch.mock.calls.filter(([to]) => to === path);

// A reply that waits until the test releases it.
export function held() {
  let release: (response: Response) => void = () => {};
  const promise = new Promise<Response>((resolve) => (release = resolve));
  return { reply: () => promise, release: (reply: () => Response) => act(async () => release(reply())) };
}

export const pass = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));

/** Hide the tab or show it, as the browser says it. */
export async function setHidden(hidden: boolean) {
  vi.spyOn(document, "hidden", "get").mockReturnValue(hidden);
  await act(async () => void document.dispatchEvent(new Event("visibilitychange")));
  await pass();
}

/** jsdom lays nothing out, so how wide a box is on the screen has to be said. */
export const widthIs = (width: number) => vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(width);

// Called at the top of a test file. Each test has fake timers, which show `now` if it's given, and leaves no
// pop-up or spy behind.
export function fakeTimersForEachTest(now?: Date) {
  beforeEach(() => {
    vi.useFakeTimers();
    if (now) vi.setSystemTime(now);
  });
  afterEach(() => {
    act(() => toast.dismiss());
    vi.useRealTimers();
    vi.restoreAllMocks();
  });
}

export async function open(path = "/") {
  window.history.pushState({}, "", path);
  const view = render(<App />);
  await pass();
  return view;
}

export const popUps = () => screen.getByRole("region", { name: "Notifications" });

// The "Are you sure?" box, and a dialog, close with a short delay.
export async function confirmWith(name: "Confirm" | "Cancel") {
  await press(name);
  await pass(500);
}

export function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label, { selector: "input" }), { target: { value } });
}

export async function typeDate(label: string, value: string) {
  const box = screen.getByRole("textbox", { name: label });
  act(() => box.focus());
  fireEvent.change(box, { target: { value } });
  fireEvent.keyDown(box, { key: "Enter" });
  await pass();
}

// Types in a search box and waits until it has searched.
export async function search(label: string, words: string) {
  type(label, words);
  await pass(500);
}

// Picks from a list. It opens with a short delay, and what's picked may be asked for only after a pause.
export async function pickFrom(label: string, choice: string) {
  fireEvent.click(screen.getByRole("combobox", { name: label }));
  await pass(50);
  fireEvent.click(screen.getByRole("option", { name: choice }));
  await pass(500);
}

export const columns = () => screen.getAllByRole("columnheader").map((cell) => cell.textContent);

/** Each row's cells but the arrow, top to bottom. */
export const rows = () =>
  screen
    .queryAllByRole("row")
    .slice(1)
    .map((line) => [...line.querySelectorAll("td")].slice(0, -1).map((cell) => cell.textContent));

// The message under a box, or nothing.
export const messageAt = (label: string) =>
  screen.getByLabelText(label, { selector: "input" }).closest('[data-slot="field"]')!.querySelector('[data-slot="field-error"]')
    ?.textContent;

export async function press(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
  await pass();
}

export async function follow(name: string) {
  fireEvent.click(screen.getByRole("link", { name }));
  await pass();
}

/** Opens a page from the menu. The top line can have a link of the same name. */
export async function followInMenu(page: string) {
  fireEvent.click(within(screen.getByRole("navigation", { name: "Pages" })).getByRole("link", { name: page }));
  await pass();
}

export const heading = (name: string) => screen.queryByRole("heading", { name });

export const whereAmI = () => screen.getByRole("navigation", { name: "Where you are" });

/** The landing page's title: it says the dashboard is open, on the Live map. */
export const dashboard = () => heading("Live map");
