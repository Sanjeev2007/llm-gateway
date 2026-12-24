import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ADMIN, VIEWER, answer, callsTo, follow, gateway, heading, held, open, pass, press, unreachable } from "../test-gateway";

const MAP = "/api/live-map?timeframe=hour";
const DAY = "/api/live-map?timeframe=day";

const app = (id: number, name: string, changes = {}) => ({ id, name, developers: 2, requests: 3, refused: 0, ...changes });
const openai = (changes = {}) => ({
  name: "openai",
  label: "OpenAI",
  is_down: false,
  models: ["gpt-6-luna"],
  mode: null,
  requests: 3,
  failed: 0,
  ...changes,
});
const anthropic = (changes = {}) =>
  openai({ name: "anthropic", label: "Anthropic", models: ["claude-haiku-5-5"], requests: 0, ...changes });
const northwind = (changes = {}) =>
  openai({ name: "northwind", label: "Northwind AI", models: ["northwind-1"], mode: "normal", requests: 0, ...changes });
const GATEWAY = { running: 1, requests: 1284, refused: 2 };
const traffic = (apps: object[], providers = [openai(), anthropic(), northwind()]) =>
  answer({ apps, gateway: GATEWAY, providers });

const openMap = (reply: ReturnType<typeof traffic>, me = ADMIN) => {
  gateway({ "/api/me": [answer(me)], [MAP]: [reply] });
  return open();
};

const nodes = () => [...document.querySelectorAll<HTMLElement>(".node")];
const node = (name: string) => nodes().find((card) => card.querySelector("b")?.textContent === name)!;
const rows = (name: string) => [...node(name).querySelectorAll(".node-row")].map((row) => row.textContent);
const labels = () => [...document.querySelectorAll(".line-label")].map((label) => label.textContent);
// The lines in the order of the cards: the apps, then the providers.
const lines = () => [...document.querySelectorAll(".lines g")];
const looks = () => lines().map((line) => line.querySelector("path")!.classList[1]);
const dots = () => lines().map((line) => line.querySelector(".dot") !== null);
const middle = (card: HTMLElement) => parseFloat(card.style.top);
const mapHeight = () => parseFloat(document.querySelector<HTMLElement>(".map-wrap")!.style.height);

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("the Live map", () => {
  it("shows each app with its developers and requests, and its name opens its page", async () => {
    await openMap(
      traffic([app(4, "Survey chat"), app(7, "Pilot", { developers: 1, requests: 1 }), app(9, "Quiet", { requests: 0 })])
    );

    expect(heading("Traffic, last hour")).toBeInTheDocument();
    expect(within(node("Survey chat")).getByText("2 developers")).toBeInTheDocument();
    expect(rows("Survey chat")).toEqual(["Last hour3 requests"]);
    expect(within(node("Pilot")).getByText("1 developer")).toBeInTheDocument();
    expect(rows("Pilot")).toEqual(["Last hour1 request"]);
    expect(rows("Quiet")).toEqual(["Last hournone"]);
    expect(screen.getByRole("link", { name: "Pilot" })).toHaveAttribute("href", "/apps/7");
  });

  it("shows what runs, came in and was refused at the gateway", async () => {
    await openMap(traffic([app(1, "Pilot")]));

    expect(rows("Gateway")).toEqual(["Running now1", "Requests, last hour1,284", "Refused, last hour2"]);
  });

  it("shows each provider's state, models and failed requests, and the fake one's mode above them", async () => {
    await openMap(
      traffic(
        [app(1, "Pilot")],
        [openai({ is_down: true, failed: 2 }), anthropic({ models: ["a", "b"] }), northwind({ mode: "never_starts", requests: 5, failed: 5 })]
      )
    );

    expect(within(node("OpenAI")).getByText("Down")).toHaveClass("bad");
    expect(rows("OpenAI")).toEqual(["Failed, last hour2"]);
    expect(within(node("Anthropic")).getByText("Up")).toHaveClass("ok");
    expect(within(node("Anthropic")).getByText("a, b")).toBeInTheDocument();
    expect(within(node("Northwind AI")).getByText("Fake")).toBeInTheDocument();
    expect(rows("Northwind AI")).toEqual(["ModeNever starts", "Failed, last hour5"]);
  });

  it("labels an app's line only when some were refused, and a provider's with its requests", async () => {
    await openMap(
      traffic([app(1, "Pilot"), app(2, "Blocked", { refused: 2 })], [openai(), anthropic({ requests: 1 }), northwind()])
    );

    expect(labels()).toEqual(["2 refused", "3 requests", "1 request", "no traffic"]);
  });

  it("puts an app's label at the height of its own card, so that it's clear whose it is", async () => {
    await openMap(traffic(Array.from({ length: 8 }, (_, i) => app(i + 1, `App ${i + 1}`, { refused: i === 1 ? 2 : 0 }))));

    expect(middle(screen.getByText("2 refused"))).toBe(middle(node("App 2")));
  });

  it("draws a moving line where requests went, and a dotted one where none did", async () => {
    await openMap(traffic([app(1, "Pilot"), app(2, "Quiet", { requests: 0 })]));

    expect(looks()).toEqual(["flowing", "quiet", "flowing", "quiet", "quiet"]);
    expect(dots()).toEqual([true, false, true, false, false]);
  });

  it.each([0, 3])("draws a provider that's marked down in red, without a dot, after %i requests", async (requests) => {
    await openMap(traffic([app(1, "Pilot")], [openai({ is_down: true, requests }), anthropic(), northwind()]));

    expect(looks()[1]).toBe("down");
    expect(dots()[1]).toBe(false);
  });

  it.each([1, 2, 3, 8, 30])("fits %i apps, with the gateway and the providers halfway down", async (count) => {
    await openMap(traffic(Array.from({ length: count }, (_, i) => app(i + 1, `App ${i + 1}`))));

    const apps = nodes().slice(0, count).map(middle);
    const between = apps.slice(1).map((top, i) => top - apps[i]);
    expect(Math.min(120, ...between)).toBe(120); // a card is lower than that, so none overlap
    expect(apps[0]).toBeGreaterThan(60);
    expect(apps[count - 1]).toBeLessThan(mapHeight() - 60);
    expect(middle(node("Gateway"))).toBeCloseTo((apps[0] + apps[count - 1]) / 2);
    expect(middle(node("Anthropic"))).toBeCloseTo(middle(node("Gateway")));

    // Each app's line ends at a height of its own, on the gateway's card.
    const ends = lines()
      .slice(0, count)
      .map((line) => Number(line.querySelector("path")!.getAttribute("d")!.split(",").at(-1)));
    expect(new Set(ends).size).toBe(count);
    for (const end of ends) {
      expect(Math.abs(end - middle(node("Gateway")))).toBeLessThanOrEqual(50);
    }
  });

  it("gives a long name whole on hover", async () => {
    const name = "A very long name for an app that nobody would type twice";
    await openMap(traffic([app(1, name)]));

    expect(screen.getByRole("link", { name })).toHaveAttribute("title", name);
  });

  it.each([
    [ADMIN, 1],
    [VIEWER, 0],
  ])("says there are no apps yet, and only an admin can add one", async (me, buttons) => {
    await openMap(traffic([]), me);

    expect(heading("No apps yet")).toBeInTheDocument();
    expect(screen.getByText("Add an app to give it a key, limits and a budget.")).toBeInTheDocument();
    expect(screen.queryAllByRole("button", { name: "New app" })).toHaveLength(buttons);
    expect(nodes()).toHaveLength(0);
  });

  it("shows a new app when the page is opened again, and doesn't load by itself", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [MAP]: [traffic([app(1, "Pilot")]), traffic([app(1, "Pilot"), app(2, "Just added")])],
    });
    await open();
    await pass(600_000);
    expect(callsTo(fetch, MAP)).toHaveLength(1);

    await follow("Usage");
    await follow("Live map");

    expect(node("Just added")).toBeInTheDocument();
  });

  it("shows it's loading, and Try again after the gateway couldn't be reached", async () => {
    const first = held();
    gateway({ "/api/me": [answer(ADMIN)], [MAP]: [first.reply, unreachable, traffic([app(1, "Pilot")])] });
    await open();
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();

    await first.release(() => new Response("", { status: 502 }));
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    await press("Try again");
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    await press("Try again");

    expect(node("Pilot")).toBeInTheDocument();
  });

  const list = () => screen.getByRole("combobox", { name: "Timeframe" });
  const description = () => screen.getByText(/^Which apps are calling/).textContent;
  async function choose(name: string) {
    fireEvent.click(list());
    await pass(50);
    fireEvent.click(screen.getByRole("option", { name }));
    await pass(500);
  }

  it("opens on the last hour and says so", async () => {
    await openMap(traffic([app(1, "Pilot")]));

    expect(list()).toHaveTextContent("Last hour");
    expect(description()).toContain("Shows the last hour,");
  });

  it.each([
    ["day", "last 24 hours"],
    ["3-days", "last 3 days"],
    ["week", "last 7 days"],
    ["month", "last 30 days"],
  ])("asks for %s from the page's address, and says the %s everywhere", async (timeframe, period) => {
    const address = `/api/live-map?timeframe=${timeframe}`;
    gateway({ "/api/me": [answer(ADMIN)], [address]: [traffic([app(1, "Pilot")])] });
    await open(`/?timeframe=${timeframe}`);

    const row = period.replace("last", "Last");
    expect(description()).toContain(`Shows the ${period},`);
    expect(heading(`Traffic, ${period}`)).toBeInTheDocument();
    expect(rows("Pilot")).toEqual([`${row}3 requests`]);
    expect(rows("Gateway")).toEqual(["Running now1", `Requests, ${period}1,284`, `Refused, ${period}2`]);
    expect(rows("OpenAI")).toEqual([`Failed, ${period}0`]);
    expect(document.body).not.toHaveTextContent(/last hour/i);
  });

  it.each([
    ["2026-12-14", "2026-12-20", "14 Dec 2026 to 20 Dec 2026"],
    ["2026-12-20", "2026-12-20", "20 Dec 2026"],
  ])("asks for the custom days %s to %s and names them", async (from, to, dates) => {
    const address = `/api/live-map?timeframe=custom&from=${from}&to=${to}`;
    gateway({ "/api/me": [answer(ADMIN)], [address]: [traffic([app(1, "Pilot")])] });
    await open(`/?timeframe=custom&from=${from}&to=${to}`);

    expect(description()).toContain(`Shows ${dates},`);
    expect(heading(`Traffic, ${dates}`)).toBeInTheDocument();
    expect(rows("Pilot")).toEqual(["These days3 requests"]);
    expect(rows("OpenAI")).toEqual(["Failed, these days0"]);
  });

  it("keeps the old map and its words until the new timeframe's answer comes", async () => {
    const slow = held();
    gateway({ "/api/me": [answer(ADMIN)], [MAP]: [traffic([app(1, "Pilot")])], [DAY]: [slow.reply] });
    await open();
    const card = node("Pilot");

    await choose("1 day");
    expect(window.location.search).toBe("?timeframe=day");
    expect(node("Pilot")).toBe(card); // not drawn anew
    expect(heading("Traffic, last hour")).toBeInTheDocument();
    expect(rows("Pilot")).toEqual(["Last hour3 requests"]);
    expect(screen.queryByRole("status", { name: "Loading" })).not.toBeInTheDocument();

    await slow.release(traffic([app(1, "Pilot", { requests: 40 })]));
    expect(node("Pilot")).toBe(card);
    expect(heading("Traffic, last 24 hours")).toBeInTheDocument();
    expect(rows("Pilot")).toEqual(["Last 24 hours40 requests"]);
  });

  it("drops an older timeframe's answer that comes late", async () => {
    const slow = held();
    gateway({ "/api/me": [answer(ADMIN)], [MAP]: [traffic([app(1, "Pilot")])], [DAY]: [slow.reply] });
    await open();

    await choose("1 day");
    await choose("Last hour");
    await slow.release(traffic([app(1, "Pilot", { requests: 40 })]));

    expect(rows("Pilot")).toEqual(["Last hour3 requests"]);
  });
});
