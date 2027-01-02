import { readFileSync } from "node:fs";
import { act, cleanup, fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  fakeTimersForEachTest,
  follow,
  gateway,
  heading,
  held,
  open as openPage,
  pass,
  pickFrom,
  press,
  refused,
  unreachable,
  widthIs,
} from "../test-gateway";

const MAP = "/api/live-map?measure=requests&timeframe=3-days";
const DAY = "/api/live-map?measure=requests&timeframe=day";

const app = (id: number, name: string, changes = {}) => ({
  id,
  name,
  requests: 3,
  refused: 0,
  failed: 0,
  blocked: null,
  ...changes,
});
const openai = (changes = {}) => ({
  name: "openai",
  label: "OpenAI",
  is_down: false,
  state: "up",
  since: null,
  models: ["gpt-6-luna"],
  mode: null,
  answered: 3,
  failed: 0,
  ...changes,
});
const anthropic = (changes = {}) =>
  openai({ name: "anthropic", label: "Anthropic", models: ["claude-haiku-5-5"], answered: 0, ...changes });
const northwind = (changes = {}) =>
  openai({ name: "northwind", label: "Northwind AI", models: ["northwind-1"], mode: "normal", answered: 0, ...changes });
const GATEWAY = { running: 1, requests: 1284, refused: 2, unknown_key: 0 };
const others = (count: number) => Array.from({ length: count }, (_, i) => ({ id: 100 + i, requests: 1, refused: 0, failed: 0 }));
const SPENT = { amount: "79.15", budget: "260.00" };
const NO_REQUESTS = { requests_per_minute: null, answered: null, reply_time: null, spent: SPENT };
const trend = (...values: (number | null)[]) => [...Array<null>(12 - values.length).fill(null), ...values];
const TILES = {
  requests_per_minute: { value: 184.2, before: 161.6, trend: trend(150, 170, 184) },
  answered: { value: 0.984, before: 0.988, refused: 2, failed: 1, trend: trend(0.99, 0.984) },
  reply_time: { p95_ms: 3200, before_p95_ms: 2900, median_ms: 1500, trend: trend(2900, 3200) },
  spent: SPENT,
};
const traffic = (
  apps: object[],
  providers = [openai(), anthropic(), northwind()],
  otherApps: object[] = [],
  tiles: object = TILES,
  gatewayNow = GATEWAY,
  moreBlocked = 0
) =>
  answer({
    price_list: "real",
    tiles,
    apps,
    more_blocked: moreBlocked,
    other_apps: otherApps,
    gateway: gatewayNow,
    providers,
  });

const openMap = (reply: ReturnType<typeof traffic>, me = ADMIN) => {
  gateway({ "/api/me": [answer(me)], [MAP]: [reply] });
  return open();
};

const MAP_NAME = /^(Budgets|Spending|Requests) from apps through the gateway to providers$/;
const theMap = () => screen.queryByRole("group", { name: MAP_NAME }) as unknown as SVGSVGElement;
// Everything that can be pointed at, in the order of the map: the left rows, the gateway, the right rows.
const flows = () => [...theMap().querySelectorAll<SVGElement>(".flow, .map-gateway")];
const numbers = () => flows().map((flow) => flow.getAttribute("aria-label")!);
// One of them, by how its numbers start: "Pilot:" or "OpenAI, failed".
const flow = (start: string) => flows().find((flow) => flow.getAttribute("aria-label")!.startsWith(start))!;
// A row's words: a left one's name, mark and count, or a right one's two lines.
const words = (start: string) =>
  [...flow(start).querySelector(".map-label, .map-end")!.children].map((part) => part.textContent);
const colour = (start: string) => flow(start).style.getPropertyValue("--c");
// How big a left row's words are: the name's size and weight, and the count's size.
const sizes = (start: string) => {
  const [name, count] = flow(start).querySelectorAll<HTMLElement>(".map-name, .map-count");
  return [name.style.fontSize, name.style.fontWeight, count.style.fontSize];
};
// Where each band of a row starts and ends, and how thick it is.
const bands = (start: string) =>
  [...flow(start).querySelectorAll("path.band")].map((path) => {
    const d = path.getAttribute("d")!.match(/-?[\d.]+/g)!.map(Number);
    return { from: d[0], to: d[6], height: d.at(-1)! - d[1] };
  });
const thickness = (start: string) => bands(start).reduce((total, band) => total + band.height, 0);
const said = () => document.querySelector(".map-say")!.textContent;
const dimming = () => theMap().classList.contains("one");

// The map with these apps. Anything else named is the gateway's.
const openBands = (
  apps: object[],
  {
    providers,
    otherApps,
    moreBlocked,
    ...changes
  }: Partial<typeof GATEWAY> & {
    providers?: ReturnType<typeof openai>[];
    otherApps?: object[];
    moreBlocked?: number;
  } = {}
) => openMap(traffic(apps, providers, otherApps, TILES, { ...GATEWAY, ...changes }, moreBlocked));

// These tests are about a map of requests, unless they say otherwise. The page itself opens with budgets.
const open = (path = "/") => openPage(`${path}${path.includes("?") ? "&" : "?"}bands=requests`);

fakeTimersForEachTest();

describe("the Live map", () => {
  it("shows each app with its requests, and its name opens its page", async () => {
    await openBands([app(4, "Survey chat"), app(7, "Pilot", { requests: 1284 }), app(9, "Quiet", { requests: 0 })]);

    expect(heading("Traffic, last 3 days")).toBeInTheDocument();
    expect(screen.getByText("Thicker = more requests")).toBeInTheDocument();
    expect(words("Survey chat:")).toEqual(["Survey chat", "3"]);
    expect(words("Pilot:")).toEqual(["Pilot", "1,284"]);
    expect(words("Quiet:")).toEqual(["Quiet", "0"]);
    expect(screen.getByRole("link", { name: /^Pilot:/ })).toHaveAttribute("href", "/apps/7?timeframe=3-days&provider=all");
    expect([...theMap().querySelectorAll("a")].map((link) => link.getAttribute("href"))).toEqual([
      "/apps/4?timeframe=3-days&provider=all",
      "/apps/7?timeframe=3-days&provider=all",
      "/apps/9?timeframe=3-days&provider=all",
      "/usage?timeframe=3-days&provider=all", // the gateway's box
    ]);
  });

  it("opens the Usage page with a click on the gateway's box, on the map's timeframe and not on Usage's own", async () => {
    const usage = "/api/usage?timeframe=3-days";
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [MAP]: [traffic([app(4, "Survey chat")])],
      [usage]: [unreachable],
    });
    await open();
    expect(flow("Gateway:")).toHaveAttribute("tabindex", "0"); // Safari's Tab key skips a link without it

    fireEvent.click(flow("Gateway:").querySelector(".rim")!);
    await pass();

    expect(window.location.pathname).toBe("/usage");
    expect(callsTo(fetch, usage)).toHaveLength(1);
  });

  it.each([
    ["band", "path.band"],
    ["name", ".map-name"],
  ])("opens the app's page with a click on its %s", async (_, part) => {
    gateway({ "/api/me": [answer(ADMIN)], [MAP]: [traffic([app(4, "Survey chat")])], "/api/apps/4": [unreachable] });
    await open();

    fireEvent.click(flow("Survey chat:").querySelector(part)!);
    await pass();

    expect(window.location.pathname).toBe("/apps/4");
  });

  it.each(["timeframe=week", "timeframe=custom&from=2026-11-26&to=2026-11-28"])(
    "opens an app's page on the map's timeframe: %s",
    async (query) => {
      gateway({
        "/api/me": [answer(ADMIN)],
        [`/api/live-map?measure=requests&${query}`]: [traffic([app(4, "Survey chat")])],
      });
      await open(`/?${query}`);

      expect(flow("Survey chat:")).toHaveAttribute("href", `/apps/4?${query}&provider=all`);
    }
  );

  it("makes one row of all other busy apps, with a thread for each, that opens the Apps page with only these", async () => {
    widthIs(1131);
    await openBands([app(1, "Pilot")], {
      otherApps: [
        { id: 30, requests: 50, refused: 1, failed: 2 },
        { id: 31, requests: 30, refused: 3, failed: 4 },
      ],
    });

    expect(words("2 other busy apps:")).toEqual(["2 other busy apps", "80"]);
    expect(flow("2 other busy apps:")).toHaveAttribute("aria-label", "2 other busy apps: 80 requests, 4 refused, 6 failed");
    expect(flow("2 other busy apps:")).toHaveAttribute("href", "/apps?others=true&measure=requests&timeframe=3-days");
    const [first, second] = bands("2 other busy apps:");
    expect(first.height / second.height).toBeCloseTo(50 / 30);
  });

  it.each([
    ["timeframe=week&also=7", "timeframe=week&also=7"],
    ["timeframe=custom&from=2026-12-14&to=2026-12-20", "timeframe=custom&from=2026-12-14&to=2026-12-20"],
  ])("says of which map the other apps are: %s", async (shown, linked) => {
    gateway({ "/api/me": [answer(ADMIN)], [`/api/live-map?measure=requests&${shown}`]: [traffic([app(7, "Pilot")], undefined, others(2))] });

    await open(`/?${shown}`);

    expect(flow("2 other busy apps:")).toHaveAttribute("href", `/apps?others=true&measure=requests&${linked}`);
  });

  it("says 1 other busy app for one", async () => {
    await openBands([app(1, "Pilot")], { otherApps: others(1) });

    expect(words("1 other busy app:")).toEqual(["1 other busy app", "1"]);
  });

  it("writes a name and its count bigger the more requests it has, by the square root beside the busiest", async () => {
    await openBands([
      app(4, "Busiest", { requests: 400 }),
      app(7, "Quarter", { requests: 100 }),
      app(9, "Quiet", { requests: 0 }),
    ]);

    expect(sizes("Busiest:")).toEqual(["17px", "620", "15px"]);
    expect(sizes("Quarter:")).toEqual(["15px", "535", "13.75px"]);
    expect(sizes("Quiet:")).toEqual(["13px", "450", "12.5px"]);
  });

  it("sets the sizes by the busiest app, and stops the other busy apps at the largest", async () => {
    await openBands([app(1, "Pilot", { requests: 100 })], {
      otherApps: [{ id: 30, requests: 400, refused: 0, failed: 0 }],
      unknown_key: 25,
    });

    expect(sizes("Pilot:")).toEqual(["17px", "620", "15px"]);
    expect(sizes("1 other busy app:")).toEqual(["17px", "620", "15px"]);
    expect(sizes("Unknown key:")).toEqual(["15px", "535", "13.75px"]);
  });

  it("stops the unknown keys at the largest too", async () => {
    await openBands([app(1, "Pilot", { requests: 100 })], { unknown_key: 900 });

    expect(sizes("Pilot:")).toEqual(["17px", "620", "15px"]);
    expect(sizes("Unknown key:")).toEqual(["17px", "620", "15px"]);
  });

  it("gives the other busy apps and unknown keys the largest size when no app of its own sent anything", async () => {
    await openBands([app(1, "Pilot", { requests: 0 })], {
      otherApps: [{ id: 30, requests: 400, refused: 0, failed: 0 }],
      unknown_key: 200,
    });

    expect(sizes("Pilot:")).toEqual(["13px", "450", "12.5px"]);
    expect(sizes("1 other busy app:")).toEqual(["17px", "620", "15px"]);
    expect(sizes("Unknown key:")).toEqual(["17px", "620", "15px"]);
  });

  it("counts an app added by the search like any other in the sizes", async () => {
    const added = traffic([app(1, "Pilot", { requests: 100 }), app(7, "Invoice bot", { requests: 400 })]);
    gateway({ "/api/me": [answer(ADMIN)], [`${MAP}&also=7`]: [added] });
    await open("/?also=7");

    expect(sizes("Invoice bot:")).toEqual(["17px", "620", "15px"]);
    expect(sizes("Pilot:")).toEqual(["15px", "535", "13.75px"]);
  });

  it("writes a name no bigger than a low row has room for, and in full size in a tall one", async () => {
    // Beside 100,000 requests of the others, Pilot's band is so thin that its row is the lowest there is.
    await openBands([app(1, "Pilot", { requests: 100 })], {
      otherApps: [{ id: 30, requests: 100_000, refused: 0, failed: 0 }],
    });

    expect(sizes("Pilot:")).toEqual(["15px", "535", "13.75px"]);
    expect(sizes("1 other busy app:")).toEqual(["17px", "620", "15px"]);
  });

  it("writes every name at its smallest when nothing has sent a request", async () => {
    await openBands([app(1, "Pilot", { requests: 0 })], { requests: 0 });

    expect(sizes("Pilot:")).toEqual(["13px", "450", "12.5px"]);
  });

  it("has no row for other busy apps or unknown keys when there are none", async () => {
    await openBands([app(1, "Pilot")]);

    expect(theMap().textContent).not.toMatch(/other busy|Unknown key/);
  });

  it("shows the requests with an unknown key in red, all refused, with no page to open", async () => {
    await openBands([app(1, "Pilot")], { unknown_key: 438 });

    expect(words("Unknown key:")).toEqual(["Unknown key", "438"]);
    expect(flow("Unknown key:")).toHaveAttribute("aria-label", "Unknown key: 438 requests, 438 refused, 0 failed");
    expect(colour("Unknown key:")).toBe("var(--band-red)");
    expect(flow("Unknown key:").tagName).toBe("g");
  });

  it("shows at the gateway how many requests came in", async () => {
    await openBands([app(1, "Pilot")]);

    expect([...flow("Gateway:").querySelectorAll("text")].map((text) => text.textContent)).toEqual([
      "Gateway",
      "1,284",
      "requests",
    ]);
  });

  it("says how many run now and how many were refused when the gateway is pointed at, and dims nothing", async () => {
    await openBands([app(1, "Pilot")]);

    fireEvent.pointerEnter(flow("Gateway:"));

    expect(said()).toBe("Gateway: 1,284 requests, 2 refused, 1 running now");
    expect(dimming()).toBe(false);
  });

  it("shows what each provider answered, with its state and models", async () => {
    await openBands([app(1, "Pilot")], {
      providers: [openai({ is_down: true, state: "down" }), anthropic({ models: ["a", "b"] }), northwind({ mode: "never_starts" })],
    });

    expect(words("OpenAI, ")).toEqual(["OpenAIMarked down", "3 · gpt-6-luna"]);
    expect(within(flow("OpenAI, ") as unknown as HTMLElement).getByText("Marked down")).toHaveClass("down");
    expect(words("Anthropic, ")).toEqual(["AnthropicUp", "0 · a, b"]);
    expect(within(flow("Anthropic, ") as unknown as HTMLElement).getByText("Up")).toHaveClass("up");
    expect(words("Northwind AI, ")).toEqual(["Northwind AIFake · Never starts", "0 · northwind-1"]);
    expect(colour("OpenAI, ")).toBe("var(--band-ok)");
  });

  it("says that a provider keeps failing, in other words than marked down, and the fake one's mode beside it", async () => {
    await openBands([app(1, "Pilot")], {
      providers: [openai({ state: "failing" }), anthropic(), northwind({ state: "failing", mode: "error" })],
    });

    expect(words("OpenAI, ")).toEqual(["OpenAIFailing", "3 · gpt-6-luna"]);
    expect(words("Northwind AI, ")).toEqual(["Northwind AIFailing · Fake · Error", "0 · northwind-1"]);
    expect(within(flow("OpenAI, ") as unknown as HTMLElement).getByText("Failing")).toHaveClass("down");
    expect(flow("OpenAI, ")).toHaveAttribute("aria-label", "OpenAI, gpt-6-luna: 3 requests. Failing");
  });

  it.each([
    ["over budget for OpenAI", "over budget: OpenAI"],
    ["no budget for Northwind AI", "no budget: Northwind AI"],
    ["too many requests: requests per minute", "too many requests"],
    ["too many at once, try again", "too many at once"],
  ])("marks a blocked app in its row, and says why when it's pointed at: %s", async (blocked, short) => {
    await openBands([app(1, "Pilot", { blocked }), app(2, "Bot")]);

    expect(words("Pilot:")).toEqual(["Pilot", short, "3"]);
    expect(words("Bot:")).toEqual(["Bot", "3"]);
    const whole = `Pilot: 3 requests, 0 refused, 0 failed. Blocked: ${blocked}`;
    expect(screen.getByRole("link", { name: whole })).toBeInTheDocument();
    fireEvent.pointerEnter(flow("Pilot:"));
    expect(said()).toBe(whole);
  });

  it("marks an added app that's blocked as blocked, and still says that it was added", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [`${MAP}&also=7`]: [traffic([app(7, "Invoice bot", { blocked: "over budget for OpenAI" })])],
    });
    await open("/?also=7");

    expect(words("Invoice bot:")).toEqual(["Invoice bot", "over budget: OpenAI", "3"]);
    expect(flow("Invoice bot:").getAttribute("aria-label")).toMatch(/Blocked: over budget for OpenAI\. Added$/);
  });

  it.each([
    [1, "and 1 more blocked app"],
    [4, "and 4 more blocked apps"],
  ])("says how many more are blocked than the map has room for: %i", async (moreBlocked, line) => {
    await openBands([app(1, "Pilot")], { moreBlocked });

    expect(screen.getByText(line)).toBeInTheDocument();
  });

  it("has no line about more blocked apps when there are none", async () => {
    await openBands([app(1, "Pilot", { blocked: "over budget for OpenAI" })]);

    expect(screen.queryByText(/more blocked/)).not.toBeInTheDocument();
  });

  it("gets a row higher for each blocked app that joins the 20 and the added one, and all of them fit", async () => {
    const apps = (count: number) => Array.from({ length: count }, (_, i) => app(i + 1, `App ${i + 1}`));
    await openBands(apps(21), { otherApps: others(3), unknown_key: 1 });
    expect(theMap()).toHaveAttribute("height", "560");
    cleanup();

    await openBands(apps(31), { otherApps: others(3), unknown_key: 1 });

    expect(theMap()).toHaveAttribute("height", String(560 + 10 * 19));
    const rows = [...theMap().querySelectorAll("a.flow > rect, g.flow > rect")];
    const ends = rows.map((row) => Number(row.getAttribute("y")) + Number(row.getAttribute("height")));
    expect(rows).toHaveLength(33);
    expect(Number(rows[0].getAttribute("y"))).toBeGreaterThanOrEqual(0);
    expect(Math.max(...ends)).toBeLessThanOrEqual(750);
  });

  it("gives what failed at a provider a red row of its own", async () => {
    await openBands([app(1, "Pilot")], {
      providers: [openai(), anthropic(), northwind({ answered: 8561, failed: 491 })],
      refused: 0,
    });

    expect(numbers().slice(-4)).toEqual([
      "OpenAI, gpt-6-luna: 3 requests. Up",
      "Anthropic, claude-haiku-5-5: 0 requests. Up",
      "Northwind AI, answered · northwind-1: 8,561 requests. Fake · Normal",
      "Northwind AI, failed: 491 requests",
    ]);
    expect(words("Northwind AI, failed")).toEqual(["Northwind AI", "491 · failed"]);
    expect(colour("Northwind AI, failed")).toBe("var(--band-red)");
    expect(flow("Northwind AI, failed").querySelector(".map-name")).toHaveClass("bad");
  });

  it("gives what the gateway refused a red row, after the providers", async () => {
    await openBands([app(1, "Pilot")], { refused: 1012 });

    expect(numbers().at(-1)).toBe("Refused, by the gateway: 1,012 requests");
    expect(words("Refused")).toEqual(["Refused", "1,012 · by the gateway"]);
    expect(colour("Refused")).toBe("var(--band-red)");
  });

  it("has no refused row when nothing was refused", async () => {
    await openBands([app(1, "Pilot")], { refused: 0 });

    expect(theMap().textContent).not.toMatch(/Refused/);
  });

  it("draws the bands as thick as their requests are many, on one scale", async () => {
    await openBands([app(1, "Big", { requests: 2000 }), app(2, "Half", { requests: 1000 })], {
      unknown_key: 500,
      requests: 3500,
      refused: 500,
      providers: [openai({ answered: 2000 }), anthropic({ answered: 1000 }), northwind()],
    });

    expect(thickness("Big:") / thickness("Half:")).toBeCloseTo(2);
    expect(thickness("Half:") / thickness("Unknown key:")).toBeCloseTo(2);
    expect(thickness("OpenAI, ") / thickness("Anthropic, ")).toBeCloseTo(2);
  });

  it("never draws a band thinner than 2 pixels, on either side", async () => {
    // A deleted app sent 300, and one request had an unknown key.
    await openBands([app(1, "Quiet", { requests: 0 })], {
      requests: 301,
      unknown_key: 1,
      refused: 1,
      providers: [openai({ answered: 300 }), anthropic(), northwind()],
    });

    expect(thickness("Unknown key:")).toBeCloseTo(2);
    expect(thickness("Refused")).toBeCloseTo(2);
  });

  it("keeps one scale when deleted apps' requests are in the gateway's number", async () => {
    // A deleted app sent 5,000, which were refused.
    await openBands([app(1, "Pilot", { requests: 51, failed: 1 })], {
      requests: 5051,
      refused: 5000,
      providers: [openai({ answered: 50 }), anthropic({ failed: 1 }), northwind()],
    });

    expect(thickness("OpenAI, ") / thickness("Pilot:")).toBeCloseTo(50 / 51);
    expect(thickness("Refused") / thickness("Pilot:")).toBeCloseTo(5000 / 51, 0);
    expect(thickness("Anthropic, failed")).toBeCloseTo(2);
  });

  it("doesn't thicken the right side for requests that are still running", async () => {
    await openBands([app(1, "Pilot", { requests: 1000 })], {
      requests: 1000,
      refused: 0,
      providers: [openai({ answered: 500 }), anthropic(), northwind()],
    });

    expect(thickness("OpenAI, ") / thickness("Pilot:")).toBeCloseTo(0.5);
  });

  it("draws a few requests at 2 pixels each, not as thick as thousands", async () => {
    await openBands([app(1, "Pilot", { requests: 3 }), app(2, "Bot", { requests: 1 })], { requests: 4 });

    expect(thickness("Pilot:")).toBeCloseTo(6);
    expect(thickness("Bot:")).toBeCloseTo(2);
  });

  it("draws more tries than requests to the gateway's height", async () => {
    await openBands([app(1, "Pilot", { requests: 1000 })], {
      requests: 1000,
      refused: 100,
      providers: [openai({ answered: 900, failed: 400 }), anthropic(), northwind()],
    });

    const right = thickness("OpenAI, answered") + thickness("OpenAI, failed") + thickness("Refused");
    expect(right).toBeCloseTo(thickness("Pilot:"));
  });

  it("builds a thick band from more parts than a thin one, and keeps the other apps' threads flat", async () => {
    // One request is then a 2 pixel band, and 100 of them a thick one.
    await openBands([app(1, "Pilot", { requests: 100 }), app(2, "Bot", { requests: 1 })], {
      otherApps: others(2),
      requests: 103,
    });
    const parts = (start: string) => flow(start).querySelectorAll(".metal path").length;

    expect(parts("Pilot:")).toBeGreaterThan(parts("Bot:"));
    expect(flow("Bot:").querySelector(".edge")).not.toBeNull();
    expect(flow("2 other busy apps:").querySelector(".edge")).toBeNull();
  });

  it("mirrors a horizon on every wide band", async () => {
    await openBands([app(1, "Big", { requests: 6000 }), app(2, "Half", { requests: 5000 })], {
      requests: 11_000,
      refused: 0,
      providers: [openai({ answered: 6000 }), anthropic({ answered: 5000 }), northwind()],
    });

    expect(flows().filter((flow) => flow.querySelector(".horizon"))).toHaveLength(4);
  });

  it("draws no horizon on a steep wide band, which would cut it up", async () => {
    // The 19 others take the lower half of the side, and the big one's band has to come down to the gateway.
    await openBands(
      [
        app(1, "Big", { requests: 100_000 }),
        ...Array.from({ length: 19 }, (_, i) => app(i + 2, `App ${i + 2}`, { requests: 1 })),
      ],
      { requests: 100_019, refused: 0, providers: [openai({ answered: 100_019 }), anthropic(), northwind()] }
    );

    expect(thickness("Big:")).toBeGreaterThan(100);
    expect(flow("Big:").querySelector(".horizon")).toBeNull();
  });

  it("takes every colour and every band that has requests into the gateway's box", async () => {
    await openBands([app(1, "Pilot"), app(2, "Quiet", { requests: 0 })], { otherApps: others(6), unknown_key: 1 });

    // Pilot, the others, the unknown keys, OpenAI and what was refused.
    const inBox = [...flow("Gateway:").querySelectorAll(".metal")];
    expect(inBox.map((band) => band.children.length)).toEqual([1, 5, 1, 1, 1]); // the others in all five colours
  });

  it("writes a long number smaller, so that it stays between the bands in the box", async () => {
    await openBands([app(1, "Pilot", { requests: 1_284_990 })], { requests: 1_284_990 });

    const number = screen.getByText("1,284,990", { selector: ".map-number" });
    expect(Number(number.getAttribute("font-size"))).toBeLessThan(12);
  });

  it("gives an app or a provider without requests its name and a 0, and no band", async () => {
    await openBands([app(1, "Pilot"), app(2, "Quiet", { requests: 0 })]);

    expect(bands("Quiet:")).toEqual([]);
    expect(bands("Anthropic, ")).toEqual([]);
    expect(bands("Pilot:")).toHaveLength(1);
    expect(bands("OpenAI, ")).toHaveLength(1);
  });

  it("repeats five colours, so that neighbours always differ, also into the other apps' threads", async () => {
    await openBands(Array.from({ length: 6 }, (_, i) => app(i + 1, `App ${i + 1}`)), { otherApps: others(2) });

    expect([1, 2, 3, 4, 5, 6].map((id) => colour(`App ${id}:`))).toEqual(
      ["a1", "a2", "a3", "a4", "a5", "a1"].map((name) => `var(--${name})`)
    );
    const threads = [...flow("2 other busy apps:").querySelectorAll<SVGElement>("path.band")];
    expect(threads.map((thread) => thread.style.getPropertyValue("--c"))).toEqual(["var(--a2)", "var(--a3)"]);
  });

  it.each([
    ["pointed at", (row: SVGElement) => fireEvent.pointerEnter(row), (row: SVGElement) => fireEvent.pointerLeave(row)],
    [
      "reached with the keyboard",
      (row: SVGElement) => act(() => row.focus()),
      (row: SVGElement) => act(() => row.blur()),
    ],
  ])("says a row's numbers when it's %s, and dims the others", async (_, to, away) => {
    await openBands([app(1, "Pilot", { requests: 661, refused: 64, failed: 36 }), app(2, "Bot")]);
    const atRest = said();

    to(flow("Pilot:"));
    expect(said()).toBe("Pilot: 661 requests, 64 refused, 36 failed");
    expect(dimming()).toBe(true);
    expect(flow("Pilot:")).toHaveClass("hit");
    expect(flow("Bot:")).not.toHaveClass("hit");

    away(flow("Pilot:"));
    expect(said()).toBe(atRest);
    expect(dimming()).toBe(false);
  });

  it("shows the row pointed at first, and the focused one's numbers again after", async () => {
    await openBands([app(1, "Pilot"), app(2, "Bot")]);
    act(() => flow("Pilot:").focus());

    fireEvent.pointerEnter(flow("Bot:"));
    expect(said()).toMatch(/^Bot:/);
    expect(flow("Pilot:")).not.toHaveClass("hit");

    fireEvent.pointerLeave(flow("Bot:"));
    expect(said()).toMatch(/^Pilot:/);
    expect(flow("Pilot:")).toHaveClass("hit");
    expect(dimming()).toBe(true);
  });

  it("says a provider's numbers when its band is pointed at", async () => {
    await openBands([app(1, "Pilot")]);

    fireEvent.pointerEnter(flow("OpenAI, "));

    expect(said()).toBe("OpenAI, gpt-6-luna: 3 requests");
  });

  it("lets the keyboard reach every row and the gateway", async () => {
    await openBands([app(1, "Pilot")], { otherApps: others(1), unknown_key: 1 });

    // A link is reached by itself.
    for (const each of flows()) {
      expect(each.tagName === "a" || each.getAttribute("tabindex") === "0").toBe(true);
    }
    expect(flows()).toHaveLength(8);
  });

  it.each([
    [[app(1, "Pilot", { requests: 29 }), app(2, "Quiet", { requests: 0 })], 100, "1 app has its own band: 29%"],
    [[app(1, "Pilot", { requests: 1 }), app(2, "Bot", { requests: 1 })], 3, "2 apps have their own band: 66%"],
    [[app(1, "Pilot", { requests: 1 })], 1000, "1 app has its own band: <1%"],
  ])("says at rest how many apps have a band and their share, cut", async (apps, requests, start) => {
    await openBands(apps, { requests });

    expect(said()).toBe(`${start} of all requests. Point at a band for its numbers.`);
  });

  it("still shows the apps and providers without any request, and divides nothing by 0", async () => {
    await openBands([app(1, "Pilot", { requests: 0 }), app(2, "Bot", { requests: 0 })], {
      running: 0,
      requests: 0,
      refused: 0,
      providers: [openai({ answered: 0 }), anthropic(), northwind()],
    });

    expect(numbers()).toHaveLength(6);
    expect(words("Pilot:")).toEqual(["Pilot", "0"]);
    expect(words("OpenAI, ")).toEqual(["OpenAIUp", "0 · gpt-6-luna"]);
    expect(theMap().querySelector("path.band")).toBeNull();
    expect(theMap().innerHTML).not.toMatch(/NaN|Infinity/);
    expect(said()).toBe("No requests in this timeframe.");
  });

  it("makes the gateway as high as the right side when only deleted apps sent something", async () => {
    await openBands([app(1, "Pilot", { requests: 0 })], {
      requests: 300,
      refused: 0,
      providers: [openai({ answered: 300 }), anthropic(), northwind()],
    });

    const box = Number(flow("Gateway:").querySelector("rect")!.getAttribute("height"));
    expect(thickness("OpenAI, ")).toBeGreaterThan(300);
    expect(box).toBeGreaterThan(thickness("OpenAI, "));
    expect(box).toBeLessThanOrEqual(560);
    expect(theMap().innerHTML).not.toMatch(/NaN|Infinity/);
  });

  it("lays its columns out as the mockup does at the mockup's width, with 10 pixels more for the names", async () => {
    widthIs(1131);
    await openBands([app(1, "Pilot")]);

    // The bands give the 10 pixels up, the left ones and the right ones in the mockup's relation.
    expect(bands("Pilot:")[0]).toMatchObject({ from: 340, to: expect.closeTo(593.9, 1) });
    expect(bands("OpenAI, ")[0]).toMatchObject({ from: expect.closeTo(689.9, 1), to: 850 });
  });

  it.each([
    [500, "760"], // narrower than the least, so it scrolls sideways
    [793, "793"], // a window of about 1100px
    [1216, "1216"], // the widest card
  ])("is drawn for a card %ipx wide as %spx", async (card, drawn) => {
    widthIs(card);
    await openBands([app(1, "Pilot")]);

    expect(theMap()).toHaveAttribute("width", drawn);
  });

  it("fits the most rows it can get into its height, without one over another", async () => {
    await openBands(
      Array.from({ length: 21 }, (_, i) => app(i + 1, `App ${i + 1}`, { requests: 500 - i })),
      {
        otherApps: others(980),
        unknown_key: 438,
        requests: 12_000,
        refused: 1012,
        providers: [
          openai({ answered: 9000, failed: 100 }),
          anthropic({ answered: 8, failed: 5 }),
          northwind({ answered: 20, failed: 491 }),
        ],
      }
    );

    const boxes = (side: string) =>
      [...theMap().querySelectorAll(side)].map((box) => {
        const holder = box.closest("foreignObject")!;
        const top = Number(holder.getAttribute("y"));
        return [top, top + Number(holder.getAttribute("height"))];
      });
    for (const [side, count] of [[".map-label", 23], [".map-end", 7]] as const) {
      const rows = boxes(side);
      expect(rows).toHaveLength(count);
      expect(rows[0][0]).toBeGreaterThanOrEqual(0);
      expect(rows.at(-1)![1]).toBeLessThanOrEqual(560);
      rows.slice(1).forEach((row, i) => expect(row[0]).toBeGreaterThanOrEqual(rows[i][1]));
    }
  });

  it("gives a long name whole on hover", async () => {
    const name = "A very long name for an app that nobody would type twice";
    await openBands([app(1, name)]);

    expect(screen.getByTitle(name)).toHaveTextContent(name);
  });

  it.each([
    [ADMIN, 1, "Add an app to give it a key, limits and a budget."],
    [VIEWER, 0, "Apps show up here once an admin adds them."],
  ])("says there are no apps yet, and only an admin can add one", async (me, buttons, words) => {
    await openMap(traffic([]), me);

    expect(heading("No apps yet")).toBeInTheDocument();
    expect(screen.getByText(words)).toBeInTheDocument();
    expect(screen.queryAllByRole("button", { name: "New app" })).toHaveLength(buttons);
    expect(theMap()).toBeNull();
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

    expect(flow("Just added:")).toBeInTheDocument();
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

    expect(flow("Pilot:")).toBeInTheDocument();
  });

  const list = () => screen.getByRole("combobox", { name: "Timeframe" });

  it("opens on the last 3 days and says so", async () => {
    await openMap(traffic([app(1, "Pilot")]));

    expect(list()).toHaveTextContent("3 days");
    expect(heading("Traffic, last 3 days")).toBeInTheDocument();
  });

  it.each([
    ["day", "last 24 hours"],
    ["3-days", "last 3 days"],
    ["week", "last 7 days"],
    ["month", "last 30 days"],
  ])("asks for %s from the page's address, and says the %s", async (timeframe, period) => {
    const address = `/api/live-map?measure=requests&timeframe=${timeframe}`;
    gateway({ "/api/me": [answer(ADMIN)], [address]: [traffic([app(1, "Pilot")])] });
    await open(`/?timeframe=${timeframe}`);

    expect(heading(`Traffic, ${period}`)).toBeInTheDocument();
    expect(words("Pilot:")).toEqual(["Pilot", "3"]);
    if (timeframe !== "3-days") expect(document.body).not.toHaveTextContent(/last 3 days/i);
  });

  it.each([
    ["2026-12-14", "2026-12-20", "14 Dec 2026 to 20 Dec 2026"],
    ["2026-12-20", "2026-12-20", "20 Dec 2026"],
  ])("asks for the custom days %s to %s and names them", async (from, to, dates) => {
    const address = `/api/live-map?measure=requests&timeframe=custom&from=${from}&to=${to}`;
    gateway({ "/api/me": [answer(ADMIN)], [address]: [traffic([app(1, "Pilot")])] });
    await open(`/?timeframe=custom&from=${from}&to=${to}`);

    expect(heading(`Traffic, ${dates}`)).toBeInTheDocument();
  });

  it("keeps the old map and its words until the new timeframe's answer comes", async () => {
    const slow = held();
    gateway({ "/api/me": [answer(ADMIN)], [MAP]: [traffic([app(1, "Pilot")])], [DAY]: [slow.reply] });
    await open();
    const row = flow("Pilot:");

    await pickFrom("Timeframe", "1 day");
    expect(window.location.search).toBe("?bands=requests&timeframe=day");
    expect(flow("Pilot:")).toBe(row); // not drawn anew
    expect(heading("Traffic, last 3 days")).toBeInTheDocument();
    expect(words("Pilot:")).toEqual(["Pilot", "3"]);
    expect(screen.queryByRole("status", { name: "Loading" })).not.toBeInTheDocument();

    await slow.release(traffic([app(1, "Pilot", { requests: 40 })]));
    expect(flow("Pilot:")).toBe(row);
    expect(heading("Traffic, last 24 hours")).toBeInTheDocument();
    expect(words("Pilot:")).toEqual(["Pilot", "40"]);
  });

  // The bands animate with CSS when their elements appear, so a new element is what plays.
  it.each([
    ["draws the bands anew for other numbers", { requests: 40 }, "up", false],
    ["keeps the bands when the same numbers come again", {}, "up", true],
    ["keeps the bands when an app is blocked now and a provider fails", { blocked: "over budget for OpenAI" }, "failing", true],
  ])("%s, and keeps the rows", async (_, changes, state, kept) => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [MAP]: [traffic([app(1, "Pilot")])],
      [DAY]: [traffic([app(1, "Pilot", changes)], [openai({ state }), anthropic(), northwind()])],
    });
    await open();
    const row = flow("Pilot:");
    const drawn = () => [...theMap().querySelectorAll("path.band")];
    const before = drawn();

    fireEvent.pointerEnter(row);
    widthIs(900);
    fireEvent.resize(window);
    drawn().forEach((band, i) => expect(band).toBe(before[i])); // neither draws anew

    await pickFrom("Timeframe", "1 day");
    expect(flow("Pilot:")).toBe(row);
    drawn().forEach((band, i) => expect(band === before[i]).toBe(kept));
  });

  const SEVERAL = {
    otherApps: others(3),
    unknown_key: 400,
    requests: 9403,
    refused: 400,
    providers: [openai({ answered: 5000, failed: 3 }), anthropic({ answered: 4000 }), northwind()],
  };
  const openSeveral = () => openBands([app(1, "Big", { requests: 5000 }), app(2, "Half", { requests: 4000 })], SEVERAL);
  const strips = () => [...document.querySelectorAll<HTMLElement>(".strip")];

  it("uses no id twice, and every id it points to is there", async () => {
    await openSeveral();
    fireEvent.pointerEnter(flow("Big:"));

    const drawing = document.querySelector(".map-drawing")!;
    const ids = [...drawing.querySelectorAll("[id]")].map((each) => each.id);
    expect(new Set(ids).size).toBe(ids.length);
    const used = [...drawing.innerHTML.matchAll(/url\(#([^)]+)\)|href="#([^"]+)"/g)].map(([, url, href]) => url ?? href);
    expect(used.length).toBeGreaterThan(0);
    expect(used.filter((id) => !ids.includes(id))).toEqual([]);
  });

  it("moves all the light on at the same moments, which is what keeps it cheap", async () => {
    await openSeveral();

    expect(strips().length).toBeGreaterThan(10);
    for (const { style } of strips()) {
      const moves = Number(style.animationTimingFunction.match(/^steps\((\d+)\)$/)![1]);
      expect(parseFloat(style.animationDuration) / moves).toBeCloseTo(0.1, 10);
      const tenths = (parseFloat(style.animationDelay) + 0.008) * 10;
      expect(tenths).toBeCloseTo(Math.round(tenths), 6);
    }
  });

  it("lets the light flow on when the window's width changes, and starts it anew with other numbers", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [MAP]: [traffic([app(1, "Pilot")])],
      [DAY]: [traffic([app(1, "Pilot", { requests: 40 })])],
    });
    await open();
    const before = strips();

    widthIs(900);
    fireEvent.resize(window);
    expect(strips().every((strip, i) => strip === before[i])).toBe(true);

    await pickFrom("Timeframe", "1 day");
    expect(strips().some((strip) => before.includes(strip))).toBe(false);
  });

  it("lets the light flow on while bands are pointed at, and veils the others", async () => {
    await openSeveral();
    const light = () => document.querySelector(".lights")!.outerHTML;
    const [before, lightBefore] = [strips(), light()];
    const clear = () => [...document.querySelectorAll(".veils > .hit")].length;

    for (const start of ["Big:", "Half:", "3 other busy apps:", "OpenAI, answered", "Refused"]) {
      fireEvent.pointerEnter(flow(start));
      expect([dimming(), clear()]).toEqual([true, 1]);
      expect(light()).toBe(lightBefore);
      fireEvent.pointerLeave(flow(start));
    }
    act(() => flow("Big:").focus());
    expect([dimming(), clear()]).toEqual([true, 1]);
    fireEvent.pointerEnter(flow("Gateway:"));
    expect([dimming(), clear()]).toEqual([false, 0]);

    expect(light()).toBe(lightBefore);
    expect(strips().every((strip, i) => strip === before[i])).toBe(true);
  });

  it("holds the light still while the page is hidden", async () => {
    await openSeveral();
    const paused = () => document.querySelector(".lights")!.classList.contains("paused");
    const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);

    fireEvent(document, new Event("visibilitychange"));
    expect(paused()).toBe(true);

    hidden.mockReturnValue(false);
    fireEvent(document, new Event("visibilitychange"));
    expect(paused()).toBe(false);
  });

  // jsdom knows no media queries, so this reads the rule itself.
  it("shows no moving light to who asked for reduced motion", () => {
    const css = readFileSync("src/pages/live-map/bands.css", "utf8");

    expect(css).toMatch(/\.lights,\s*\.over-light \{\s*@media \(prefers-reduced-motion: reduce\) \{\s*display: none;/);
  });

  it("draws no NaN in the light either when nothing was sent", async () => {
    await openBands([app(1, "Pilot", { requests: 0 })], {
      requests: 0,
      refused: 0,
      providers: [openai({ answered: 0 }), anthropic(), northwind()],
    });

    expect(document.querySelector(".map-drawing")!.innerHTML).not.toMatch(/NaN|Infinity/);
  });

  it("drops an older timeframe's answer that comes late", async () => {
    const slow = held();
    gateway({ "/api/me": [answer(ADMIN)], [MAP]: [traffic([app(1, "Pilot")])], [DAY]: [slow.reply] });
    await open();

    await pickFrom("Timeframe", "1 day");
    await pickFrom("Timeframe", "3 days");
    await slow.release(traffic([app(1, "Pilot", { requests: 40 })]));

    expect(words("Pilot:")).toEqual(["Pilot", "3"]);
  });
});

describe("the Live map's bands of money", () => {
  const BUDGETS = "/api/live-map?measure=budget&timeframe=3-days";
  const SPENDING = "/api/live-map?measure=spent&timeframe=3-days";
  // A map with these amounts: of each app, of the others, of all of them, and of OpenAI and Anthropic.
  const amounts = (apps: string[], others: string[], othersAmount: string, all: string, [first, second]: string[]) =>
    answer({
      price_list: "real",
      tiles: TILES,
      apps: apps.map((amount, i) => app(i + 1, `App ${i + 1}`, { amount })),
      other_apps: others.map((amount, i) => ({ id: 100 + i, requests: 1, refused: 0, failed: 0, amount })),
      other_apps_amount: othersAmount,
      gateway: { ...GATEWAY, unknown_key: 5, amount: all },
      providers: [
        openai({ failed: 2, amount: first }),
        anthropic({ amount: second }),
        northwind({ amount: "0.00" }),
      ],
    });
  const BUDGET_MAP = amounts(["150.00", "50.00", "0.00"], ["30.00", "20.10"], "50.10", "250.10", ["200.00", "50.10"]);
  const SPENT_MAP = amounts(["0.003", "0.001"], [], "0.00", "0.004", ["0.004", "0.00"]);
  const NONE = amounts(["0.00"], [], "0.00", "0.00", ["0.00", "0.00"]);
  const server = (replies: Parameters<typeof gateway>[0] = {}) =>
    gateway({ "/api/me": [answer(ADMIN)], [BUDGETS]: [BUDGET_MAP], [SPENDING]: [SPENT_MAP], [MAP]: [traffic([app(1, "Pilot")])], ...replies });
  const pick = async (name: string) => {
    fireEvent.click(screen.getByRole("radio", { name }));
    await pass();
  };
  const inBox = () => [...flow("Gateway:").querySelectorAll("text")].map((text) => text.textContent);

  it("opens with the monthly budgets, and says so", async () => {
    server();
    await openPage();

    expect(screen.getAllByRole("radio").map((radio) => radio.textContent)).toEqual(["Budget", "Spent", "Requests"]);
    expect(screen.getByRole("radio", { name: "Budget" })).toBeChecked();
    expect(heading("Monthly budgets")).toBeInTheDocument();
    expect(screen.getByText("Thicker = bigger budget")).toBeInTheDocument();
    expect(inBox()).toEqual(["Gateway", "$250.10", "a month"]);
    expect(said()).toBe("2 apps have their own band: 79% of all budgets. Point at a band for its numbers.");
  });

  it("has a row for each app, the others together and each provider, and none for what has no money", async () => {
    server();
    await openPage();

    expect(numbers()).toEqual([
      "App 1: $150.00 a month",
      "App 2: $50.00 a month",
      "App 3: $0.00 a month",
      "2 other apps: $50.10 a month",
      "Gateway: $250.10 a month",
      "OpenAI, gpt-6-luna: $200.00 a month. Up",
      "Anthropic, claude-haiku-5-5: $50.10 a month. Up",
      "Northwind AI, northwind-1: $0.00 a month. Fake · Normal",
    ]);
    expect(words("App 1:")).toEqual(["App 1", "$150.00"]);
    expect(words("OpenAI, ")).toEqual(["OpenAIUp", "$200.00 · gpt-6-luna"]);
    expect(flow("2 other apps:")).toHaveAttribute("href", "/apps?others=true&measure=budget&timeframe=3-days");
  });

  it("draws the bands as thick as their money is much, and none for $0", async () => {
    server();
    await openPage();

    expect(thickness("App 1:") / thickness("App 2:")).toBeCloseTo(3);
    expect(thickness("OpenAI, ") / thickness("App 2:")).toBeCloseTo(4);
    const [first, second] = bands("2 other apps:");
    expect(first.height / second.height).toBeCloseTo(30 / 20.1);
    expect(bands("App 3:")).toEqual([]);
    expect(bands("Northwind AI, ")).toEqual([]);
  });

  it("draws a small total as thick as a big one, and sizes its names alike", async () => {
    server();
    await openPage("/?bands=spent");

    expect(thickness("App 1:")).toBeGreaterThan(300);
    expect(thickness("App 1:") / thickness("App 2:")).toBeCloseTo(3);
    expect(sizes("App 1:")).toEqual(["17px", "620", "15px"]);
  });

  it("shows another measure with a click, marks it as the one that's on, and keeps it in the address", async () => {
    server();
    await openPage();

    await pick("Spent");
    expect(screen.getByRole("radio", { name: "Spent" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "Budget" })).not.toBeChecked();
    expect(window.location.search).toBe("?bands=spent");
    expect(heading("Spent, last 3 days")).toBeInTheDocument();
    expect(screen.getByText("Thicker = more spent")).toBeInTheDocument();
    expect(inBox()).toEqual(["Gateway", "$0.0040", "spent"]);
    expect(numbers()[0]).toBe("App 1: $0.0030 spent");
    expect(said()).toMatch(/: 100% of all spending\./);

    await pick("Requests");
    expect(window.location.search).toBe("?bands=requests");
    expect(heading("Traffic, last 3 days")).toBeInTheDocument();
    expect(numbers()[0]).toBe("Pilot: 3 requests, 0 refused, 0 failed");
  });

  it("keeps the old map and its words until the new measure's answer comes", async () => {
    const slow = held();
    server({ [SPENDING]: [slow.reply] });
    await openPage();

    await pick("Spent");
    expect(screen.getByRole("radio", { name: "Spent" })).toBeChecked();
    expect(heading("Monthly budgets")).toBeInTheDocument();
    expect(numbers()[0]).toBe("App 1: $150.00 a month");

    await slow.release(SPENT_MAP);
    expect(heading("Spent, last 3 days")).toBeInTheDocument();
    expect(numbers()[0]).toBe("App 1: $0.0030 spent");
  });

  it("opens with budgets when the address names no measure there is", async () => {
    server();
    await openPage("/?bands=height");

    expect(heading("Monthly budgets")).toBeInTheDocument();
  });

  it.each([
    ["budget", BUDGETS, "No budgets yet."],
    ["spent", SPENDING, "Nothing spent in this timeframe."],
  ])("says when there's no %s, and still has the pick", async (bands, address, none) => {
    server({ [address]: [NONE] });
    await openPage(`/?bands=${bands}`);

    expect(said()).toBe(none);
    expect(screen.getAllByRole("radio")).toHaveLength(3);
    expect(theMap().querySelector("path.band")).toBeNull();
    expect(document.querySelector(".map-drawing")!.innerHTML).not.toMatch(/NaN|Infinity/);
  });

  it.each([
    ["budget", BUDGETS, "No budgets for Anthropic yet."],
    ["spent", SPENDING, "Nothing spent at Anthropic in this timeframe."],
  ])("says that it's one provider's when there's no %s there", async (bands, address, none) => {
    server({ [`${address}&provider=anthropic`]: [NONE] });
    await openPage(`/?bands=${bands}&provider=anthropic`);

    expect(said()).toBe(none);
  });
});

describe("the Live map of one provider", () => {
  const OPENAI = `${MAP}&provider=openai`;
  const NOTE = "Requests refused before any provider was called aren't in these numbers.";
  const all = traffic([app(1, "Pilot"), app(2, "Bot")], undefined, others(3));
  const atOpenai = traffic([app(1, "Pilot")], [openai()], others(2), TILES, { ...GATEWAY, refused: 0 });
  const server = (replies: Parameters<typeof gateway>[0] = {}) =>
    gateway({ "/api/me": [answer(ADMIN)], [MAP]: [all], [OPENAI]: [atOpenai], ...replies });

  it("opens with all of them, and shows one with a pick, which stays in the address", async () => {
    server();
    await open();
    expect(screen.getByRole("combobox", { name: "Provider" })).toHaveTextContent("All providers");
    expect(screen.queryByText(NOTE)).not.toBeInTheDocument();

    await pickFrom("Provider", "OpenAI");

    expect(window.location.search).toBe("?bands=requests&provider=openai");
    expect(numbers().map((each) => each.split(":")[0])).toEqual([
      "Pilot",
      "2 other busy apps",
      "Gateway",
      "OpenAI, gpt-6-luna",
    ]);
    expect(screen.getByText(NOTE)).toBeInTheDocument();
  });

  it("goes back to all of them", async () => {
    server();
    await open("/?provider=openai");

    await pickFrom("Provider", "All providers");

    expect(window.location.search).toBe("?bands=requests");
    expect(flow("Bot:")).toBeInTheDocument();
  });

  it("takes the provider along to an app's page and to the other apps", async () => {
    server();
    await open("/?provider=openai");

    expect(flow("Pilot:")).toHaveAttribute("href", "/apps/1?timeframe=3-days&provider=openai");
    expect(flow("2 other busy apps:")).toHaveAttribute(
      "href",
      "/apps?others=true&measure=requests&timeframe=3-days&provider=openai"
    );
  });

  it("shows all of them for a name that's no provider", async () => {
    server();
    await open("/?provider=mistral");

    expect(flow("Bot:")).toBeInTheDocument();
  });

  const none = { running: 0, requests: 0, refused: 0, unknown_key: 0 };
  const EMPTY = traffic([], [openai({ answered: 0 })], [], NO_REQUESTS, none);
  const listOf = (...statuses: string[]) => answer({ apps: statuses.map((status, id) => ({ id, status })), more: false });

  it("is an empty map when nobody called it, and doesn't say there are no apps", async () => {
    server({ [OPENAI]: [EMPTY], "/api/apps": [listOf("active", "deleted")] });
    await open("/?provider=openai");

    expect(heading("No apps yet")).not.toBeInTheDocument();
    expect(numbers()).toEqual(["Gateway: 0 requests, 0 refused, 0 running now", "OpenAI, gpt-6-luna: 0 requests. Up"]);
    expect(theMap().querySelector("path.band")).toBeNull();
    expect(document.querySelector(".map-drawing")!.innerHTML).not.toMatch(/NaN|Infinity/);
    expect(said()).toBe("No requests to OpenAI in this timeframe.");
  });

  it.each([
    ["there are none", []],
    ["all are deleted", ["deleted"]],
  ])("says there are no apps yet when %s, as without a provider", async (_, statuses) => {
    server({ [OPENAI]: [EMPTY], "/api/apps": [listOf(...statuses)] });
    await open("/?provider=openai");

    expect(heading("No apps yet")).toBeInTheDocument();
    expect(theMap()).toBeNull();
  });

  it("doesn't ask for the list of apps while the map has some", async () => {
    const fetch = server();
    await open("/?provider=openai");

    expect(callsTo(fetch, "/api/apps")).toHaveLength(0);
  });
});

describe("the Live map's search for an app", () => {
  const SEARCH = "POST /api/apps/search";
  const also = (id: number, timeframe = "3-days") => `/api/live-map?measure=requests&timeframe=${timeframe}&also=${id}`;
  const row = ([id, name, status = "active"]: [id: number, name: string, status?: string], developers: string[] = []) => ({
    id,
    name,
    status,
    found_by_developers: developers,
  });
  const page = (more: boolean, names: [id: number, name: string, status?: string][]) =>
    answer({ price_list: "real", more, apps: names.map((app) => row(app)) });
  const found = (...names: [id: number, name: string, status?: string][]) => page(false, names);
  // The map with the busiest app, and with an added one before it.
  const PILOT = app(1, "Pilot");
  const BOT = app(7, "Invoice bot", { requests: 0 });
  const HELPER = app(8, "Invoice helper", { requests: 1 });
  const mapWith = (...apps: object[]) => traffic(apps, undefined, others(2));

  const box = () => screen.getByRole<HTMLInputElement>("combobox", { name: "Add an app to the map" });
  const options = () => screen.queryAllByRole("option").map((option) => option.textContent);
  const status = () => document.querySelector('[data-slot="combobox-status"]')?.textContent;
  const names = () =>
    [...theMap().querySelectorAll('a[href^="/apps/"] .map-name')].map((name) => name.textContent);
  const count = (name: string) => flow(`${name}:`).querySelector(".map-count")!.textContent;
  const marked = (name: string) => within(flow(`${name}:`) as unknown as HTMLElement).queryByText("Added");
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

  it("writes a field's word right, boxes it and asks for that, but not key:, which finds nothing here", async () => {
    const fetch = server();
    await open();

    fireEvent.focus(box());
    fireEvent.input(box(), { target: { value: "name:invoice key:abc" } });
    await pass(500);

    expect(box()).toHaveValue("Name:invoice key:abc");
    expect([...document.querySelectorAll(".field-words mark")].map((mark) => mark.textContent)).toEqual(["Name:"]);
    expect(sent(fetch)).toEqual(["Name:invoice key:abc"]);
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

    expect(asked()).toBe("?bands=requests&also=7");
    expect(names()).toEqual(["Invoice bot", "Pilot"]);
    expect(count("Invoice bot")).toBe("0");
    expect(marked("Invoice bot")).toBeInTheDocument();
    expect(marked("Pilot")).not.toBeInTheDocument();
    expect(box().value).toBe("Invoice bot");
    expect(words("2 other busy apps:")).toEqual(["2 other busy apps", "2"]);
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("says in the added app's label that it was added", async () => {
    server();
    await open("/?also=7");

    expect(flow("Invoice bot:")).toHaveAccessibleName("Invoice bot: 0 requests, 0 refused, 0 failed. Added");
    expect(flow("Pilot:")).toHaveAccessibleName("Pilot: 3 requests, 0 refused, 0 failed");
  });

  it("is used with the keyboard alone", async () => {
    server();
    await open();

    await typeSearch("invoice");
    await hit("ArrowDown");
    await hit("ArrowDown");
    await hit("Enter");

    expect(asked()).toBe("?bands=requests&also=8");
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

    expect(asked()).toBe("?bands=requests&also=8");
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

    expect(asked()).toBe("?bands=requests");
    expect(names()).toEqual(["Pilot"]);
    expect(box().value).toBe("");
  });

  it("says which developer found an app, and keeps to the name once it's picked", async () => {
    server({
      [SEARCH]: [
        answer({
          price_list: "real",
          more: false,
          apps: [row([7, "Invoice bot"], ["Omar Farouk"]), row([8, "Invoice helper"])],
        }),
      ],
    });
    await open();

    await typeSearch("omar");
    expect(options()).toEqual(["Invoice botDeveloper: Omar Farouk", "Invoice helper"]);
    expect(screen.getByRole("option", { name: "Invoice bot Developer: Omar Farouk" })).toHaveAttribute(
      "title",
      "Invoice bot. Developer: Omar Farouk"
    );
    fireEvent.click(screen.getByRole("option", { name: /Invoice bot/ }));
    await pass(50);

    expect(box().value).toBe("Invoice bot");
    expect(words("Invoice bot:")[0]).toBe("Invoice bot");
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
    expect(count("Invoice bot")).toBe("9");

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

// The four tiles.
const tile = (label: string) => screen.getByText(label, { selector: ".tile-label" }).closest<HTMLElement>(".tile")!;
// A tile's number, the line under it and its note.
const says = (label: string) => [...tile(label).children].slice(1).map((line) => line.textContent);
const smallLine = (label: string) => tile(label).querySelector(".small-line");
const toneOf = (label: string) => tile(label).querySelector(".tile-under > span")!.className;
const LABELS = ["Requests per minute", "Answered", "Reply time, p95", "Spent this month"];
const openTiles = (tiles: object) => openMap(traffic([app(1, "Pilot")], undefined, [], tiles));

describe("the Live map's tiles", () => {
  it("show each number, how far it is from the period before, and what belongs under it", async () => {
    await openTiles(TILES);

    expect(LABELS.map(says)).toEqual([
      ["184", "▲ 14% vs the 3 days before", ""],
      ["98.4%", "▼ 0.4 pts vs the 3 days before", "refused 2 · failed 1"],
      ["3.2 s", "▲ 0.3 s vs the 3 days before", "median 1.5 s"],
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
    // It's drawn whole when a narrow tile makes it smaller.
    expect(smallLine("Requests per minute")).toHaveAttribute("viewBox", "0 0 96 28");
    expect(smallLine("Spent this month")).toBeNull();
  });

  it("turn a shorter reply and fewer requests the other way round", async () => {
    await openTiles({
      ...TILES,
      requests_per_minute: { ...TILES.requests_per_minute, value: 0.5, before: 1 },
      reply_time: { ...TILES.reply_time, p95_ms: 800 },
    });

    expect(says("Requests per minute").slice(0, 2)).toEqual(["0.5", "▼ 50% vs the 3 days before"]);
    expect(toneOf("Requests per minute")).toBe("bad");
    expect(says("Reply time, p95").slice(0, 2)).toEqual(["800 ms", "▼ 2.1 s vs the 3 days before"]);
    expect(toneOf("Reply time, p95")).toBe("good");
  });

  it("show no arrow and no colour where nothing changed", async () => {
    await openTiles({ ...TILES, answered: { ...TILES.answered, before: 0.984 } });

    expect(says("Answered")[1]).toBe("0.0 pts vs the 3 days before");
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

    expect(says("Spent this month")[1]).toBe("<1% of $63,915.00 budget");
  });

  it.each([
    ["day", "vs the 24 hours before"],
    ["3-days", "vs the 3 days before"],
    ["week", "vs the 7 days before"],
    ["month", "vs the 30 days before"],
    ["custom&from=2026-12-01&to=2026-12-02", "vs the period before"],
  ])("name the period before of %s", async (timeframe, words) => {
    gateway({ "/api/me": [answer(ADMIN)], [`/api/live-map?measure=requests&timeframe=${timeframe}`]: [traffic([app(1, "Pilot")])] });
    await open(`/?timeframe=${timeframe}`);

    expect(says("Requests per minute")[1]).toBe(`▲ 14% ${words}`);
  });

  it("aren't shown before there are apps", async () => {
    await openMap(traffic([]));

    expect(document.querySelector(".tile")).toBeNull();
  });

  it("come with the Demo prices tag when that list is in use", async () => {
    await openMap(answer({ price_list: "demo", tiles: TILES, apps: [app(1, "Pilot")], other_apps: [], gateway: GATEWAY, providers: [] }));

    expect(screen.getByText("Demo prices")).toBeInTheDocument();
  });

  it("come without it at real prices", async () => {
    await openTiles(TILES);

    expect(screen.queryByText("Demo prices")).toBeNull();
  });
});

describe("the Live map: where the timeframe list is", () => {
  it.each([
    ["while it loads", () => held().reply],
    ["when it can't be loaded", () => unreachable],
    ["with the map", () => traffic([app(1, "Pilot")])],
  ])("is the first row of the page %s", async (_, reply) => {
    gateway({ "/api/me": [answer(ADMIN)], [MAP]: [reply()] });

    await open();

    const list = screen.getByRole("combobox", { name: "Timeframe" });
    expect(document.querySelector(".live-map")!.firstElementChild!.contains(list)).toBe(true);
  });
});

describe("the Live map's box of a provider", () => {
  const LIST = "/api/providers";
  const DOWN = "POST /api/providers/openai/down";
  const UP = "POST /api/providers/openai/up";
  // This year, whichever it is: a date of another year is shown with its year.
  const SINCE = `${new Date().getFullYear()}-12-20T14:05:00`;

  const list = (openaiDown = false, anthropicDown = false) =>
    answer({
      providers: [
        openai({ is_down: openaiDown }),
        anthropic({ is_down: anthropicDown }),
        northwind(),
      ],
    });
  const marked = () => openai({ state: "down", is_down: true, since: SINCE });
  const mapWith = (first: ReturnType<typeof openai>) => traffic([app(1, "Pilot")], [first, anthropic(), northwind()]);
  const box = (label = "OpenAI") => screen.queryByRole("dialog", { name: label });
  const row = (label = "OpenAI") => screen.getByRole("button", { name: new RegExp(`^${label},`) });
  const openBox = async (label = "OpenAI") => {
    fireEvent.click(row(label));
    await pass();
    return box(label)!;
  };
  const confirmWith = async (button: "Confirm" | "Cancel") => {
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: button }));
    await pass();
  };

  const openWith = async (first = openai(), me = ADMIN, extra: Parameters<typeof gateway>[0] = {}) => {
    const fetch = gateway({ "/api/me": [answer(me)], [MAP]: [mapWith(first)], [LIST]: [list()], ...extra });
    await open();
    return fetch;
  };

  // The "Are you sure?" box can close it.
  const openBoxIfClosed = async () => {
    if (!box()) await openBox();
  };

  it("makes each provider's row a button, and no other row", async () => {
    await openWith(openai({ failed: 2 }));

    const buttons = within(theMap() as unknown as HTMLElement).getAllByRole("button");
    expect(buttons.map((button) => button.getAttribute("aria-label")!.split(",")[0])).toEqual([
      "OpenAI",
      "Anthropic",
      "Northwind AI",
    ]);
    expect(row()).toHaveAttribute("aria-haspopup", "dialog");
    expect(row()).toHaveAttribute("aria-expanded", "false");
    expect(row()).toHaveAttribute("tabindex", "0");
  });

  it("shows the state, and no date when nothing saved says since when", async () => {
    await openWith();

    const shown = await openBox();

    expect(row()).toHaveAttribute("aria-expanded", "true");
    expect(shown).toHaveTextContent("OpenAIUp");
    expect(shown).not.toHaveTextContent(/since|Marked/i);
    expect(within(shown).getByRole("button", { name: "Mark down" })).toBeInTheDocument();
  });

  it.each([
    ["up", "Up", "Marked up 20 Dec 14:05"],
    ["down", "Marked down", "Since 20 Dec 14:05"],
  ])("says since when a provider is %s", async (state, words, since) => {
    await openWith(openai({ state, is_down: state === "down", since: SINCE }));

    const shown = await openBox();

    expect(shown).toHaveTextContent(words);
    expect(shown).toHaveTextContent(since);
    expect(within(shown).getByRole("button", { name: state === "down" ? "Mark up" : "Mark down" })).toBeInTheDocument();
  });

  it.each([
    [59, "Since "],
    [61, "For over an hour"],
  ])("says since when, or that it's over an hour, for a failing that began %i minutes ago", async (minutes, words) => {
    await openWith(openai({ state: "failing", since: new Date(Date.now() - minutes * 60_000).toISOString() }));

    expect(await openBox()).toHaveTextContent(words);
  });

  it("keeps Tab inside", async () => {
    await openWith();
    const shown = await openBox();

    const button = within(shown).getByRole("button", { name: "Mark down" });
    act(() => button.focus());
    // false: the box took the key over, or the browser would move the focus on to the page.
    expect(fireEvent.keyDown(button, { key: "Tab" })).toBe(false);

    expect(shown).toContainElement(document.activeElement as HTMLElement);
    expect(box()).toBeInTheDocument();
  });

  it("closes when the map comes again without its provider", async () => {
    const fetch = await openWith(marked(), ADMIN, {
      [MAP]: [mapWith(marked()), traffic([app(1, "Pilot")], [anthropic()])],
      [LIST]: [list(true)],
      [UP]: [answer({})],
    });
    await openBox();

    await press("Mark up");

    expect(callsTo(fetch, "/api/providers/openai/up")).toHaveLength(1);
    expect(box()).not.toBeInTheDocument();
  });

  it("asks before marking down, and the map and the box show it at once", async () => {
    const fetch = await openWith(openai(), ADMIN, {
      [MAP]: [mapWith(openai()), mapWith(marked())],
      [DOWN]: [answer({})],
    });
    await openBox();

    await press("Mark down");
    expect(screen.getByRole("alertdialog", { name: "Mark OpenAI down?" })).toHaveAccessibleDescription(
      "Requests to OpenAI will go to Anthropic, and be charged to that budget, until you mark it up."
    );
    await confirmWith("Cancel");
    expect(callsTo(fetch, "/api/providers/openai/down")).toHaveLength(0);

    await openBoxIfClosed();
    await press("Mark down");
    await confirmWith("Confirm");

    expect(callsTo(fetch, "/api/providers/openai/down")).toHaveLength(1);
    expect(flow("OpenAI,")).toHaveAttribute("aria-label", expect.stringContaining("Marked down"));
    await openBoxIfClosed();
    expect(within(box()!).getByRole("button", { name: "Mark up" })).toBeInTheDocument();
  });

  it("marks up straight away", async () => {
    const fetch = await openWith(marked(), ADMIN, {
      [MAP]: [mapWith(marked()), mapWith(openai())],
      [LIST]: [list(true)],
      [UP]: [answer({})],
    });
    await openBox();

    await press("Mark up");

    expect(callsTo(fetch, "/api/providers/openai/up")).toHaveLength(1);
    expect(flow("OpenAI,")).toHaveAttribute("aria-label", expect.stringContaining("Up"));
  });

  it("warns that the other one is down too, also on a map of one provider", async () => {
    await openWith(openai(), ADMIN, { [LIST]: [list(false, true)] });
    await openBox();

    await press("Mark down");

    expect(screen.getByRole("alertdialog")).toHaveAccessibleDescription(
      "Anthropic is down too, so requests to both will be refused until you mark one up."
    );
    await confirmWith("Cancel");
  });

  it("says so and loads the map again when another admin was first", async () => {
    await openWith(openai(), ADMIN, {
      [MAP]: [mapWith(openai()), mapWith(marked())],
      [DOWN]: [refused(409, "out_of_date", "OpenAI is already down")],
    });
    await openBox();
    await press("Mark down");

    await confirmWith("Confirm");

    expect(screen.getByRole("region", { name: /notifications/i })).toHaveTextContent("OpenAI is already down");
    expect(flow("OpenAI,")).toHaveAttribute("aria-label", expect.stringContaining("Marked down"));
  });

  it("shows a viewer the box without a button, and asks for nothing more", async () => {
    const fetch = await openWith(marked(), VIEWER);
    const before = callsTo(fetch, LIST).length; // the provider pick has read the models

    const shown = await openBox();

    expect(shown).toHaveTextContent("Marked down");
    expect(within(shown).queryByRole("button", { name: /Mark/ })).not.toBeInTheDocument();
    expect(callsTo(fetch, LIST)).toHaveLength(before);
  });

  it("shows only the mode for Northwind AI", async () => {
    await openWith();

    const shown = await openBox("Northwind AI");

    expect(shown).toHaveTextContent(/^Northwind AIMode: Normal$/);
    expect(within(shown).queryByRole("button", { name: /Mark/ })).not.toBeInTheDocument();
  });

  it.each(["Escape", "a click outside"])("closes on %s", async (by) => {
    await openWith();
    await openBox();

    if (by === "Escape") {
      fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    } else {
      fireEvent.pointerDown(document.body);
      fireEvent.click(document.body);
    }
    await pass();

    expect(box()).not.toBeInTheDocument();
    expect(row()).toHaveAttribute("aria-expanded", "false");
  });

  it("opens with Enter, and gives the focus back on Escape", async () => {
    await openWith();
    act(() => row().focus());

    fireEvent.keyDown(row(), { key: "Enter" });
    await pass();
    expect(box()).toBeInTheDocument();
    expect(box()).toContainElement(document.activeElement as HTMLElement);

    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    await pass();
    expect(document.activeElement).toBe(row());
  });
});
