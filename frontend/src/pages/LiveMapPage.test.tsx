import { act, fireEvent, screen, within } from "@testing-library/react";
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
const SPENT = { amount: "79.15", budget: "260.00" };
const NO_REQUESTS = { requests_per_minute: null, answered: null, reply_time: null, spent: SPENT };
const trend = (...values: (number | null)[]) => [...Array<null>(12 - values.length).fill(null), ...values];
const TILES = {
  requests_per_minute: { value: 184.2, before: 161.6, trend: trend(150, 170, 184) },
  answered: { value: 0.984, before: 0.988, refused: 2, failed: 1, trend: trend(0.99, 0.984) },
  reply_time: { p95_ms: 3200, before_p95_ms: 2900, median_ms: 1500, trend: trend(2900, 3200) },
  spent: SPENT,
};
const traffic = (apps: object[], providers = [openai(), anthropic(), northwind()], notShown = 0, tiles: object = TILES) =>
  answer({ price_list: "real", tiles, apps, apps_not_shown: notShown, gateway: GATEWAY, providers });

const openMap = (reply: ReturnType<typeof traffic>, me = ADMIN) => {
  gateway({ "/api/me": [answer(me)], [MAP]: [reply] });
  return open();
};

const nodes = () => [...document.querySelectorAll<HTMLElement>(".node")];
const node = (name: string) => nodes().find((card) => card.querySelector("b")?.textContent === name)!;
const rows = (name: string) => [...node(name).querySelectorAll(".node-row")].map((row) => row.textContent);
const sub = (name: string) => node(name).querySelector(".sub")!.textContent;
const end = (name: string) => [...node(name).querySelectorAll(".node-end span")].map((part) => part.textContent);
const labels = () => [...document.querySelectorAll(".line-label")].map((label) => label.textContent);
// The lines in the order of the cards: the apps, then the providers.
const lines = () => [...document.querySelectorAll(".lines g")];
const looks = () => lines().map((line) => line.querySelector("path")!.classList[1]);
const dots = () => lines().map((line) => line.querySelector(".dot") !== null);
const middle = (card: HTMLElement) => parseFloat(card.style.top);
const mapHeight = () => parseFloat(document.querySelector<HTMLElement>(".map-wrap")!.style.height);
const appCards = () => nodes().filter((card) => card.querySelector("a"));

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
    expect(sub("Survey chat")).toBe("2 developers · 3 requests");
    expect(sub("Pilot")).toBe("1 developer · 1 request");
    expect(sub("Quiet")).toBe("2 developers · no requests");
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
    expect(end("OpenAI")).toEqual(["Down", "2 failed"]);
    expect(within(node("Anthropic")).getByText("Up")).toHaveClass("ok");
    expect(sub("Anthropic")).toBe("a, b");
    expect(sub("Northwind AI")).toBe("northwind-1 · Never starts");
    expect(end("Northwind AI")).toEqual(["Fake", "5 failed"]);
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

  it.each([1, 2, 3, 8, 21])("fits %i apps, with the gateway and the providers beside the first", async (count) => {
    await openMap(traffic(Array.from({ length: count }, (_, i) => app(i + 1, `App ${i + 1}`))));

    const apps = appCards().map(middle);
    const between = apps.slice(1).map((top, i) => top - apps[i]);
    expect(Math.min(72, ...between)).toBe(72); // a card is lower than that, so none overlap
    expect(apps[0]).toBeGreaterThan(60);
    expect(apps[count - 1]).toBeLessThan(mapHeight() - 30);
    // The same place however many apps there are, so it's in sight when the page opens.
    expect(middle(node("Gateway"))).toBe(160);
    expect(middle(node("Anthropic"))).toBe(160);
    // Up to three apps are centred on the gateway, and more of them start at the top.
    expect(count > 3 ? apps[0] : (apps[0] + apps[count - 1]) / 2).toBe(count > 3 ? 76 : 160);

    // Each app's line ends at a height of its own, on the gateway's card.
    const ends = lines()
      .slice(0, count)
      .map((line) => Number(line.querySelector("path")!.getAttribute("d")!.split(",").at(-1)));
    expect(new Set(ends).size).toBe(count);
    for (const end of ends) {
      expect(Math.abs(end - middle(node("Gateway")))).toBeLessThanOrEqual(50);
    }
  });

  it.each([
    [980, "+980 more"],
    [1234, "+1,234 more"],
  ])("counts the %i apps that aren't drawn under the apps", async (notShown, words) => {
    await openMap(traffic([app(1, "Pilot")], undefined, notShown));

    const line = screen.getByText(words);
    expect(parseFloat(line.style.top)).toBeGreaterThan(middle(node("Pilot")) + 30);
    expect(parseFloat(line.style.top)).toBeLessThan(mapHeight());
  });

  it("says nothing of more apps when all are drawn", async () => {
    await openMap(traffic([app(1, "Pilot")]));

    expect(document.body).not.toHaveTextContent(/more/);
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
  async function choose(name: string) {
    fireEvent.click(list());
    await pass(50);
    fireEvent.click(screen.getByRole("option", { name }));
    await pass(500);
  }

  it("opens on the last hour and says so", async () => {
    await openMap(traffic([app(1, "Pilot")]));

    expect(list()).toHaveTextContent("Last hour");
    expect(heading("Traffic, last hour")).toBeInTheDocument();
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

    expect(heading(`Traffic, ${period}`)).toBeInTheDocument();
    expect(sub("Pilot")).toBe("2 developers · 3 requests");
    expect(rows("Gateway")).toEqual(["Running now1", `Requests, ${period}1,284`, `Refused, ${period}2`]);
    expect(document.body).not.toHaveTextContent(/last hour/i);
  });

  it.each([
    ["2026-12-14", "2026-12-20", "14 Dec 2026 to 20 Dec 2026"],
    ["2026-12-20", "2026-12-20", "20 Dec 2026"],
  ])("asks for the custom days %s to %s and names them", async (from, to, dates) => {
    const address = `/api/live-map?timeframe=custom&from=${from}&to=${to}`;
    gateway({ "/api/me": [answer(ADMIN)], [address]: [traffic([app(1, "Pilot")])] });
    await open(`/?timeframe=custom&from=${from}&to=${to}`);

    expect(heading(`Traffic, ${dates}`)).toBeInTheDocument();
    expect(rows("Gateway")).toContain("Requests, this period1,284");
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
    expect(sub("Pilot")).toBe("2 developers · 3 requests");
    expect(screen.queryByRole("status", { name: "Loading" })).not.toBeInTheDocument();

    await slow.release(traffic([app(1, "Pilot", { requests: 40 })]));
    expect(node("Pilot")).toBe(card);
    expect(heading("Traffic, last 24 hours")).toBeInTheDocument();
    expect(sub("Pilot")).toBe("2 developers · 40 requests");
  });

  it("drops an older timeframe's answer that comes late", async () => {
    const slow = held();
    gateway({ "/api/me": [answer(ADMIN)], [MAP]: [traffic([app(1, "Pilot")])], [DAY]: [slow.reply] });
    await open();

    await choose("1 day");
    await choose("Last hour");
    await slow.release(traffic([app(1, "Pilot", { requests: 40 })]));

    expect(sub("Pilot")).toBe("2 developers · 3 requests");
  });
});

describe("the Live map's search for an app", () => {
  const SEARCH = "POST /api/apps/search";
  const also = (id: number, timeframe = "hour") => `/api/live-map?timeframe=${timeframe}&also=${id}`;
  const page = (more: boolean, names: [id: number, name: string, status?: string][]) =>
    answer({ price_list: "real", more, apps: names.map(([id, name, status = "active"]) => ({ id, name, status })) });
  const found = (...names: [id: number, name: string, status?: string][]) => page(false, names);
  // The map with the busiest app, and with an added one before it.
  const PILOT = app(1, "Pilot");
  const BOT = app(7, "Invoice bot", { requests: 0 });
  const HELPER = app(8, "Invoice helper", { requests: 1 });
  const mapWith = (...apps: object[]) => traffic(apps, undefined, 981 - apps.length);

  const box = () => screen.getByRole<HTMLInputElement>("combobox", { name: "Add an app to the map" });
  const options = () => screen.queryAllByRole("option").map((option) => option.textContent);
  const status = () => document.querySelector('[data-slot="combobox-status"]')?.textContent;
  const names = () => appCards().map((card) => card.querySelector("b")!.textContent);
  const asked = () => window.location.search;

  async function typeSearch(words: string, wait = 500) {
    fireEvent.focus(box());
    fireEvent.change(box(), { target: { value: words } });
    await pass(wait);
  }
  // As a person types: over what's selected, or else where the cursor is. fireEvent.change alone replaces it all.
  async function typeOn(words: string) {
    for (const letter of words) {
      const { value, selectionStart, selectionEnd } = box();
      fireEvent.change(box(), { target: { value: value.slice(0, selectionStart!) + letter + value.slice(selectionEnd!) } });
      box().setSelectionRange(selectionStart! + 1, selectionStart! + 1);
    }
    await pass(500);
  }
  async function pick(name: string) {
    fireEvent.click(screen.getByRole("option", { name }));
    await pass(50);
  }
  const hit = async (key: string) => {
    fireEvent.keyDown(box(), { key });
    await pass(50);
  };

  const server = (more: Parameters<typeof gateway>[0] = {}) =>
    gateway({
      "/api/me": [answer(VIEWER)],
      [MAP]: [mapWith(PILOT)],
      [also(7)]: [mapWith(BOT, PILOT)],
      [also(8)]: [mapWith(HELPER, PILOT)],
      [SEARCH]: [found([7, "Invoice bot"], [8, "Invoice helper"])],
      ...more,
    });

  const sent = (fetch: ReturnType<typeof gateway>) =>
    callsTo(fetch, "/api/apps/search").map(([, init]) => JSON.parse(String(init!.body)).search);

  it("asks half a second after typing stops, for the words without spaces around them", async () => {
    const fetch = server();
    await open();

    await typeSearch("  inv", 300);
    await typeSearch("  invoice ", 499);
    expect(sent(fetch)).toEqual([]);
    expect(status()).toBe("Searching…");
    await pass(1);

    expect(sent(fetch)).toEqual(["invoice"]);
    expect(options()).toEqual(["Invoice bot", "Invoice helper"]);
    expect(status()).toBe("2 apps");
  });

  it("asks at once on Enter", async () => {
    const fetch = server();
    await open();

    await typeSearch("invoice", 100);
    await hit("Enter");

    expect(sent(fetch)).toEqual(["invoice"]);
    await pass(1000);
    expect(sent(fetch)).toEqual(["invoice"]);
  });

  it("asks nothing and offers nothing for only spaces", async () => {
    const fetch = server();
    await open();

    await typeSearch("   ", 1000);

    expect(sent(fetch)).toEqual([]);
    expect(options()).toEqual([]);
  });

  it("adds the picked app first, with its own numbers, and keeps it in the address", async () => {
    server();
    await open();

    await typeSearch("invoice");
    await pick("Invoice bot");

    expect(asked()).toBe("?also=7");
    expect(names()).toEqual(["Invoice bot", "Pilot"]);
    expect(sub("Invoice bot")).toBe("2 developers · no requests");
    expect(within(node("Invoice bot")).getByText("Added")).toBeInTheDocument();
    expect(within(node("Pilot")).queryByText("Added")).not.toBeInTheDocument();
    expect(box().value).toBe("Invoice bot");
    expect(screen.getByText("+979 more")).toBeInTheDocument();
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("is used with the keyboard alone", async () => {
    server();
    await open();

    await typeSearch("invoice");
    await hit("ArrowDown");
    await hit("ArrowDown");
    await hit("Enter");

    expect(asked()).toBe("?also=8");
    expect(names()).toEqual(["Invoice helper", "Pilot"]);
  });

  it("names the picked app in the box while its map is on the way", async () => {
    const slow = held();
    server({ [also(7)]: [slow.reply] });
    await open();

    await typeSearch("invoice");
    await pick("Invoice bot");

    expect(box().value).toBe("Invoice bot");
    expect(names()).toEqual(["Pilot"]);
    await slow.release(mapWith(BOT, PILOT));
    expect(names()).toEqual(["Invoice bot", "Pilot"]);
    expect(box().value).toBe("Invoice bot");
  });

  it("replaces the added app with another", async () => {
    server();
    await open();
    await typeSearch("invoice");
    await pick("Invoice bot");

    await typeSearch("helper");
    await pick("Invoice helper");

    expect(asked()).toBe("?also=8");
    expect(names()).toEqual(["Invoice helper", "Pilot"]);
    expect(box().value).toBe("Invoice helper");
  });

  it.each([
    ["a click", async () => pick("Invoice bot")],
    [
      "the keyboard",
      async () => {
        await hit("ArrowDown");
        await hit("Enter");
      },
    ],
  ])("takes the next search over the name picked with %s, by typing on", async (_, take) => {
    const fetch = server();
    await open();
    act(() => box().focus());
    await typeOn("invoice");
    await take();
    expect(box().value).toBe("Invoice bot");

    await typeOn("helper");

    expect(box().value).toBe("helper");
    expect(sent(fetch).at(-1)).toBe("helper");
  });

  it("selects the added app's name again on a click in the box", async () => {
    server();
    await open("/?also=7");
    act(() => box().focus());
    box().setSelectionRange(3, 3);

    fireEvent.mouseUp(box());
    await pass(50);

    expect([box().selectionStart, box().selectionEnd]).toEqual([0, "Invoice bot".length]);
  });

  it("keeps a part of the added app's name that was dragged over", async () => {
    server();
    await open("/?also=7");
    act(() => box().focus());
    box().setSelectionRange(0, 7);

    fireEvent.mouseUp(box());
    await pass(50);

    expect([box().selectionStart, box().selectionEnd]).toEqual([0, 7]);
  });

  it("empties the box once the map comes without the added app", async () => {
    server({ [also(7, "day")]: [mapWith(PILOT)] });
    await open();
    await typeSearch("invoice");
    await pick("Invoice bot");
    expect(box().value).toBe("Invoice bot");

    // It was deleted meanwhile.
    fireEvent.click(screen.getByRole("combobox", { name: "Timeframe" }));
    await pass(50);
    fireEvent.click(screen.getByRole("option", { name: "1 day" }));
    await pass(500);

    expect(names()).toEqual(["Pilot"]);
    expect(box().value).toBe("");
    expect(screen.queryByRole("button", { name: "Take Invoice bot off the map" })).not.toBeInTheDocument();
  });

  it("offers nothing after a failed search, and asks again on Enter", async () => {
    const fetch = server({ [SEARCH]: [found([7, "Invoice bot"]), unreachable, found([8, "Invoice helper"])] });
    await open();
    await typeSearch("invoice");

    await typeSearch("invoices");

    expect(status()).toBe("Couldn't search the apps");
    expect(options()).toEqual([]);
    await hit("Enter");
    expect(sent(fetch)).toEqual(["invoice", "invoices", "invoices"]);
    expect(options()).toEqual(["Invoice helper"]);
  });

  it.each([
    ["its button", async () => fireEvent.click(screen.getByRole("button", { name: "Take Invoice bot off the map" }))],
    ["emptying the box", async () => fireEvent.change(box(), { target: { value: "" } })],
  ])("takes the added app off again with %s", async (_, takeOff) => {
    server();
    await open("/?also=7");

    await takeOff();
    await pass(50);

    expect(asked()).toBe("");
    expect(names()).toEqual(["Pilot"]);
    expect(box().value).toBe("");
  });

  it("opens with the app of the address, so that a reload keeps it", async () => {
    server();
    await open("/?also=7");

    expect(names()).toEqual(["Invoice bot", "Pilot"]);
    expect(box().value).toBe("Invoice bot");
  });

  it("keeps the added app under another timeframe, and the timeframe when an app is added", async () => {
    server({
      [DAY]: [mapWith(PILOT)],
      [also(7, "day")]: [mapWith(app(7, "Invoice bot", { requests: 9 }), PILOT)],
      [also(8, "day")]: [mapWith(HELPER, PILOT)],
    });
    await open("/?also=7");

    fireEvent.click(screen.getByRole("combobox", { name: "Timeframe" }));
    await pass(50);
    fireEvent.click(screen.getByRole("option", { name: "1 day" }));
    await pass(500);
    expect(new URLSearchParams(asked()).get("also")).toBe("7");
    expect(new URLSearchParams(asked()).get("timeframe")).toBe("day");
    expect(sub("Invoice bot")).toBe("2 developers · 9 requests");

    await typeSearch("invoice");
    await pick("Invoice helper");
    expect(new URLSearchParams(asked()).get("timeframe")).toBe("day");
    expect(names()).toEqual(["Invoice helper", "Pilot"]);
  });

  it.each(["pilot", "0", "-3", "1.5", "2147483648", ""])(
    "shows the map without an app for also=%s in the address",
    async (value) => {
      const fetch = server();
      await open(`/?also=${value}`);

      expect(callsTo(fetch, MAP)).toHaveLength(1);
      expect(names()).toEqual(["Pilot"]);
      expect(box().value).toBe("");
    }
  );

  it("shows the map without an app that doesn't exist or is deleted", async () => {
    server({ [also(99)]: [mapWith(PILOT)] });
    await open("/?also=99");

    expect(names()).toEqual(["Pilot"]);
    expect(box().value).toBe("");
    expect(screen.queryByText("Added")).not.toBeInTheDocument();
  });

  it("doesn't offer deleted apps", async () => {
    server({ [SEARCH]: [found([7, "Invoice bot"], [9, "Invoice old", "deleted"])] });
    await open();

    await typeSearch("invoice");

    expect(options()).toEqual(["Invoice bot"]);
    expect(status()).toBe("1 app");
  });

  const FIFTY = Array.from({ length: 50 }, (_, i): [number, string] => [i + 10, `App ${i + 10}`]);

  it("offers every app of the gateway's answer, and asks for more letters when there are more", async () => {
    server({ [SEARCH]: [page(true, FIFTY)] });
    await open();

    await typeSearch("app");

    expect(options()).toHaveLength(50);
    expect(status()).toBe("The first 50 apps. Type more to narrow them down");
  });

  it("doesn't ask for more letters when only deleted apps are left out", async () => {
    server({ [SEARCH]: [page(true, [[7, "Invoice bot"], [9, "Invoice old", "deleted"]])] });
    await open();

    await typeSearch("invoice");

    expect(status()).toBe("1 app");
  });

  it.each([
    ["nothing is found", found(), "No apps match"],
    ["only deleted apps are found", found([9, "Old", "deleted"]), "No apps match"],
    ["the gateway can't be reached", unreachable, "Couldn't search the apps"],
  ])("says so when %s", async (_, reply, words) => {
    server({ [SEARCH]: [reply] });
    await open();

    await typeSearch("x");

    expect(options()).toEqual([]);
    expect(status()).toBe(words);
    expect(names()).toEqual(["Pilot"]);
  });

  it("drops an older search's answer that comes late", async () => {
    const slow = held();
    server({ [SEARCH]: [slow.reply, found([8, "Invoice helper"])] });
    await open();

    await typeSearch("inv");
    await typeSearch("helper");
    await slow.release(found([7, "Invoice bot"]));

    expect(options()).toEqual(["Invoice helper"]);
  });
});

// Task 141: the four tiles.
const tile = (label: string) => screen.getByText(label, { selector: ".tile-label" }).closest<HTMLElement>(".tile")!;
// A tile's number, the line under it and its note.
const says = (label: string) => [...tile(label).children].slice(1).map((line) => line.textContent);
const smallLine = (label: string) => tile(label).querySelector(".small-line");
const toneOf = (label: string) => tile(label).querySelector(".tile-under > span")!.className;
const LABELS = ["Requests per minute", "Answered", "Reply time, p95", "Spent this month"];
const openTiles = (tiles: object) => openMap(traffic([app(1, "Pilot")], undefined, 0, tiles));

describe("the Live map's tiles", () => {
  it("show each number, how far it is from the period before, and what belongs under it", async () => {
    await openTiles(TILES);

    expect(LABELS.map(says)).toEqual([
      ["184", "▲ 14% vs the hour before", ""],
      ["98.4%", "▼ 0.4 pts vs the hour before", "refused 2 · failed 1"],
      ["3.2 s", "▲ 0.3 s vs the hour before", "median 1.5 s"],
      ["$79.15", "30% of $260.00 budget", ""],
    ]);
  });

  it("colour a change for the better or the worse, and say with an arrow which way it went", async () => {
    await openTiles(TILES);

    // More requests are good. Fewer answered and a longer reply are bad.
    expect(LABELS.slice(0, 3).map(toneOf)).toEqual(["good", "bad", "bad"]);
    expect(LABELS.slice(0, 3).map((label) => within(tile(label)).getByRole("img").getAttribute("aria-label"))).toEqual([
      "up",
      "down",
      "up",
    ]);
    expect(smallLine("Requests per minute")).toHaveClass("good");
    expect(smallLine("Answered")).toHaveClass("bad");
    // Only the parts with something to say have a point, and the line is decoration.
    expect(smallLine("Requests per minute")).toHaveAttribute("aria-hidden", "true");
    expect(smallLine("Requests per minute")!.querySelector("polyline")!.getAttribute("points")!.split(" ")).toHaveLength(3);
    expect(smallLine("Spent this month")).toBeNull();
  });

  it("turn a shorter reply and fewer requests the other way round", async () => {
    await openTiles({
      ...TILES,
      requests_per_minute: { ...TILES.requests_per_minute, value: 0.5, before: 1 },
      reply_time: { ...TILES.reply_time, p95_ms: 800 },
    });

    expect(says("Requests per minute").slice(0, 2)).toEqual(["0.5", "▼ 50% vs the hour before"]);
    expect(toneOf("Requests per minute")).toBe("bad");
    expect(says("Reply time, p95").slice(0, 2)).toEqual(["800 ms", "▼ 2.1 s vs the hour before"]);
    expect(toneOf("Reply time, p95")).toBe("good");
  });

  it("show no arrow and no colour where nothing changed", async () => {
    await openTiles({ ...TILES, answered: { ...TILES.answered, before: 0.984 } });

    expect(says("Answered")[1]).toBe("0.0 pts vs the hour before");
    expect(within(tile("Answered")).queryByRole("img")).toBeNull();
    expect(toneOf("Answered")).toBe("");
    expect(smallLine("Answered")).toHaveClass("small-line", { exact: true });
  });

  it("show no change without a period before", async () => {
    await openTiles({
      ...TILES,
      requests_per_minute: { ...TILES.requests_per_minute, before: null },
      answered: { ...TILES.answered, before: null },
      reply_time: { ...TILES.reply_time, before_p95_ms: null },
    });

    expect(LABELS.slice(0, 3).map((label) => says(label)[1])).toEqual(["", "", ""]);
    expect(smallLine("Requests per minute")).toHaveClass("small-line", { exact: true });
  });

  it("show a dash, no line and no change without requests in the timeframe", async () => {
    await openTiles(NO_REQUESTS);

    expect(LABELS.slice(0, 3).map(says)).toEqual(Array(3).fill(["–", "", ""]));
    expect(document.querySelector(".small-line")).toBeNull();
    expect(says("Spent this month")[0]).toBe("$79.15");
  });

  it("don't show one failure in thousands as 100%, and say when there's no budget", async () => {
    await openTiles({
      ...TILES,
      answered: { ...TILES.answered, value: 1999 / 2000 },
      spent: { amount: "0.00", budget: "0.00" },
    });

    expect(says("Answered")[0]).toBe("99.9%");
    expect(says("Spent this month")).toEqual(["$0.00", "no monthly budget", ""]);
  });

  it("show 29 of 100 as 29%, not as the 28.999 it computes to", async () => {
    await openTiles({ ...TILES, spent: { amount: "29.00", budget: "100.00" } });

    expect(says("Spent this month")[1]).toBe("29% of $100.00 budget");
  });

  it("don't call a little spending 0% of the budget", async () => {
    await openTiles({ ...TILES, spent: { amount: "13.74", budget: "63915.00" } });

    expect(says("Spent this month")[1]).toBe("<1% of $63915.00 budget");
  });

  it.each([
    ["day", "vs the 24 hours before"],
    ["3-days", "vs the 3 days before"],
    ["week", "vs the 7 days before"],
    ["month", "vs the 30 days before"],
    ["custom&from=2026-12-01&to=2026-12-02", "vs the period before"],
  ])("name the period before of %s", async (timeframe, words) => {
    gateway({ "/api/me": [answer(ADMIN)], [`/api/live-map?timeframe=${timeframe}`]: [traffic([app(1, "Pilot")])] });
    await open(`/?timeframe=${timeframe}`);

    expect(says("Requests per minute")[1]).toBe(`▲ 14% ${words}`);
  });

  it("aren't shown before there are apps", async () => {
    await openMap(traffic([]));

    expect(document.querySelector(".tile")).toBeNull();
  });

  it("come with the Demo prices tag when that list is in use", async () => {
    await openMap(answer({ price_list: "demo", tiles: TILES, apps: [app(1, "Pilot")], apps_not_shown: 0, gateway: GATEWAY, providers: [] }));

    expect(screen.getByText("Demo prices")).toBeInTheDocument();
  });

  it("come without it at real prices", async () => {
    await openTiles(TILES);

    expect(screen.queryByText("Demo prices")).toBeNull();
  });
});

// Where the cards and labels are, at a width given to the map: jsdom lays nothing out.
describe("the Live map's room for the gateway and the labels", () => {
  const openAt = async (width: number, providers: object[]) => {
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(width);
    await openMap(traffic([app(1, "Pilot", { refused: 1 })], providers as never));
  };
  const wrap = () => document.querySelector<HTMLElement>(".map-wrap")!;
  const labelLeft = () => parseFloat(document.querySelector<HTMLElement>(".line-label")!.style.left);

  it("keeps the gateway's card under the column's title and inside the map with one app and one provider", async () => {
    await openAt(1100, [openai()]);

    // The card is 132px tall, and the titles end 32px down.
    expect(middle(node("Gateway")) - 66).toBeGreaterThan(32);
    expect(middle(node("Gateway")) + 66).toBeLessThan(mapHeight());
    expect(middle(node("Pilot"))).toBe(middle(node("Gateway")));
    expect(middle(node("OpenAI"))).toBe(middle(node("Gateway")));
  });

  it.each([
    // the map's width, and the labels
    [760, true], // a 1070px window: 74px between the columns
    [960, true], // the narrowest with wide cards: 100px
    [1131, false], // a 1440px window
  ])("breaks the labels in two at %ipx only where the columns stand close", async (width, tight) => {
    await openAt(width, [openai(), anthropic(), northwind()]);

    expect(wrap().classList.contains("tight")).toBe(tight);
    // The app's label stays between its card and the gateway's, so at most halfway across.
    const card = node("Pilot");
    const from = parseFloat(card.style.left) + parseFloat(card.style.width);
    expect(labelLeft() - from).toBeLessThanOrEqual((parseFloat(node("Gateway").style.left) - from) / 2);
  });
});
