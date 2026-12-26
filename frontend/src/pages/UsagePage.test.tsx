// The Usage page (task 153), inside the whole app with a stand-in gateway.
import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { AppUsage, BudgetBarOfApp, Usage, UsageStep, UsageTotals } from "../api";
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
  refused,
  popUps,
  loggedOut,
  open,
  pass,
  pickFrom,
  press,
  unreachable,
  widthIs,
  type Reply,
  USAGE_TOTAL as TOTAL,
} from "../test-gateway";

const NOW = new Date(2026, 11, 23, 15, 0, 0);
const MONTH = "/api/usage?timeframe=month";
const WEEK = "/api/usage?timeframe=week";
// Further east than any browser the tests run in, so a day's name read in the browser's zone would be the day before.
const GATEWAY_ZONE = "+14:00";

/** A day of November, as the gateway on its own clock sends it. */
const day = (date: number, more: Partial<UsageTotals> = {}): UsageStep => ({
  ...TOTAL,
  starts_at: `2026-11-${date}T00:00:00${GATEWAY_ZONE}`,
  ...more,
});
const DAYS = [day(26, { demo_cost: "0.1063", requests: 36 }), day(27), day(28)];

function row(app: AppUsage["app"], more: Partial<AppUsage> = {}): AppUsage {
  return { app, ...TOTAL, last_request: new Date(2026, 11, 22, 23, 15).toISOString(), ...more };
}
const PILOT = row({ id: 7, name: "Pilot", deleted: false });

const report = (more: Partial<Usage> = {}): Usage => ({
  price_list: "demo",
  step: "day",
  total: TOTAL,
  before: null,
  series: DAYS,
  models: [
    {
      provider: "northwind",
      model: "northwind-1",
      requests: 551,
      tokens_in: 9947,
      tokens_out: 7192,
      real_cost: "0.0039",
      demo_cost: "1.9358",
      median_ms: 2070,
    },
  ],
  reasons: [
    { status: "refused", reason: "key cancelled", requests: 62 },
    { status: "failed", reason: "provider failed", requests: 35 },
  ],
  apps: [PILOT],
  ...more,
});

async function openUsage(reply: Reply = answer(report()), me: object = ADMIN) {
  const fetch = gateway({ "/api/me": [answer(me)], [MONTH]: [reply] });
  await open("/usage");
  return fetch;
}
/** Opens the page on another timeframe than its own, as its address says it. */
async function openOn(query: string, reply: Reply = answer(report())) {
  gateway({ "/api/me": [answer(ADMIN)], [`/api/usage?${query}`]: [reply] });
  await open(`/usage?${query}`);
}
/** Hourly steps, up to 14:00 on 23 December. */
const hourly = (count: number): UsageStep[] =>
  Array.from({ length: count }, (_, i) => ({
    ...TOTAL,
    starts_at: new Date(2026, 11, 23, 15 - count + i).toISOString(),
  }));

/** The tile with this label: its number and the line under it. */
function tile(label: string) {
  const [box] = screen.getAllByText(label).flatMap((text) => text.closest<HTMLElement>(".tile") ?? []);
  return [box.querySelector(".figure")!.textContent, box.querySelector(".note")!.textContent];
}

const card = (title: string) => within(screen.getByRole("heading", { level: 2, name: title }).closest("section")!);
const graph = (title: string) => screen.getByRole("img", { name: new RegExp(`^${title}`) });
/** Points at a step of a graph, and gives what the tooltip says. */
function pointAt(title: string, step: number) {
  fireEvent.pointerEnter(graph(title).querySelectorAll("rect.step")[step]);
  return graph(title).parentElement!.querySelector(".tip")!.textContent;
}
/** The names under a graph, left to right. */
const axis = (title: string) =>
  [...graph(title).querySelectorAll('text[text-anchor="middle"]')].map((name) => name.textContent);
/** The cells of the rows of a card's table. */
const tableOf = (title: string) =>
  card(title)
    .getAllByRole("row")
    .slice(1)
    .map((line) => [...line.querySelectorAll("td")].map((cell) => cell.textContent));

fakeTimersForEachTest(NOW);

describe("Usage page: the tiles", () => {
  it("opens on 1 month, with four tiles from the gateway's totals", async () => {
    await openUsage();

    expect(screen.getByRole("combobox", { name: "Timeframe" })).toHaveTextContent("1 month");
    expect(screen.getByText("Added up from the request log.")).toBeInTheDocument();
    expect(tile("Cost (demo)")).toEqual(["$1.9358", "real $0.0039"]);
    expect(tile("Tokens")).toEqual(["17,139", "In 9,947 Out 7,192"]); // 9,947 + 7,192 = 17,139
    expect(tile("Requests")).toEqual(["648", "$0.0030 each on average"]);
    expect(screen.queryByText("Answered", { selector: ".tile .label" })).not.toBeInTheDocument();
    expect(tile("Reply time, p95")).toEqual(["3.9 s", "median 2.1 s"]);
    expect(screen.getByText("Demo prices")).toBeInTheDocument();
  });

  it("has no demo mark and no second cost with real prices", async () => {
    await openUsage(answer(report({ price_list: "real" })));

    expect(tile("Cost")).toEqual(["$0.0039", ""]);
    expect(screen.queryByText("Demo prices")).not.toBeInTheDocument();
    expect(screen.queryByText("(demo)", { exact: false })).not.toBeInTheDocument();
  });

  it("shows dashes while no reply has come", async () => {
    const running = { requests: 1, done: 0, refused: 0, failed: 0, median_ms: null, p95_ms: null };
    await openUsage(answer(report({ total: { ...TOTAL, ...running }, apps: [{ ...PILOT, ...running }] })));

    expect(tile("Reply time, p95")).toEqual(["—", ""]);
    expect(tableOf("By app")[0][5]).toBe("—"); // the median reply
  });

  /** The points of the small line in the Tokens tile, each as [x, y]. */
  const smallLine = () =>
    screen
      .getByText("Tokens", { selector: ".tile .label" })
      .closest(".tile")!
      .querySelector("polyline")!
      .getAttribute("points")!
      .split(" ")
      .map((point) => point.split(",").map(Number));

  // While the timeframe runs, its last step isn't over yet.
  it.each([
    ["timeframe=month", 2],
    ["timeframe=custom&from=2026-11-26&to=2026-12-23", 2],
    ["timeframe=custom&from=2026-11-26&to=2026-11-28", 3],
  ])("leaves the last step out of the small lines only of a timeframe that runs: %s", async (query, points) => {
    await openOn(query);

    expect(smallLine()).toHaveLength(points);
  });

  it("draws a short flat line for the only step there is", async () => {
    await openUsage(answer(report({ series: DAYS.slice(0, 1) })));

    const [[from, height], [to, sameHeight]] = smallLine();
    expect(to - from).toBeGreaterThan(0);
    expect(to - from).toBeLessThan(20);
    expect(sameHeight).toBe(height);
  });
});

describe("Usage page: the graphs", () => {
  it.each([
    ["Cost", "Cost (demo)", "$1.9358"],
    ["Tokens", "Tokens", "17,139"],
    ["Requests", "Requests", "648"],
  ])("says the same sum of %s over the graph as in its tile", async (pick, label, sum) => {
    await openUsage();

    fireEvent.click(screen.getByRole("radio", { name: pick }));
    await pass();

    expect(card(`${pick} per day`).getByText(`${sum} in 30 days`)).toBeInTheDocument();
    expect(tile(label)[0]).toBe(sum);
    expect(graph(`${pick} per day`)).toHaveAccessibleName(`${pick} per day, ${sum} in 30 days`);
  });

  it.each([
    ["Cost", "26 NovCost$0.1063"],
    ["Tokens", "26 NovTokens17,139"],
    ["Requests", "26 NovRequests36"],
  ])("shows a day's %s when it's pointed at", async (pick, said) => {
    await openUsage();
    fireEvent.click(screen.getByRole("radio", { name: pick }));
    await pass();

    expect(pointAt(`${pick} per day`, 0)).toBe(said);
  });

  it("hides the tooltip when the pointer leaves the graph", async () => {
    await openUsage();
    pointAt("Cost per day", 0);

    fireEvent.pointerLeave(graph("Cost per day"));

    expect(document.querySelector(".tip")).not.toBeInTheDocument();
  });

  it("shows a day's refused and failed, and its reply times", async () => {
    await openUsage();

    expect(pointAt("Refused and failed per day", 1)).toBe("27 NovRefused62Failed35");
    expect(pointAt("Reply time per day", 2)).toBe("28 Novp953.9 sMedian2.1 s");
  });

  it("names each graph for screen readers with its totals or its range", async () => {
    await openUsage(answer(report({ series: [day(26, { p95_ms: 840, median_ms: 500 }), day(27)] })));

    expect(graph("Refused and failed")).toHaveAccessibleName("Refused and failed per day: 62 refused, 35 failed");
    expect(graph("Reply time")).toHaveAccessibleName(
      "Reply time per day: p95 from 840 ms to 3.9 s, median from 500 ms to 2.1 s"
    );
  });

  it("has words with the colours", async () => {
    await openUsage();

    const unanswered = card("Refused and failed per day");
    expect(unanswered.getByText("Refused 62")).toBeInTheDocument();
    expect(unanswered.getByText("Failed 35")).toBeInTheDocument();
    expect(card("Reply time per day").getByText("p95")).toBeInTheDocument();
    expect(card("Reply time per day").getByText("Median")).toBeInTheDocument();
  });

  it("breaks a line at a step without a value, and draws a lone step as a dot", async () => {
    const none = { p95_ms: null, median_ms: null };
    const series = [day(22), day(23), day(24, none), day(25), day(26, none), day(27), day(28)];
    await openUsage(answer(report({ series })));

    // Two lines, each with a part before the first gap, a dot between the gaps, and a part after.
    const reply = graph("Reply time per day");
    expect(reply.querySelectorAll(".wire")).toHaveLength(4);
    expect(reply.querySelectorAll("circle")).toHaveLength(2);
    expect(pointAt("Reply time per day", 2)).toBe("24 Novp95—Median—");
  });

  it.each([
    ["5-minutes", "timeframe=hour", "per 5 minutes", "14:35", "23 Dec 14:35"],
    ["hour", "timeframe=day", "per hour", "14:35", "23 Dec 14:35"],
    ["month", "timeframe=custom&from=2026-01-01&to=2026-12-23", "per month", "Dec 2026", "Dec 2026"],
  ] as const)("names steps of %s to fit", async (step, query, per, name, full) => {
    const startsAt =
      step === "month" ? `2026-12-01T00:00:00${GATEWAY_ZONE}` : new Date(2026, 11, 23, 14, 35).toISOString();
    await openOn(query, answer(report({ step, series: [{ ...TOTAL, starts_at: startsAt }] })));

    expect(axis(`Cost ${per}`)).toEqual([name]);
    expect(pointAt(`Cost ${per}`, 0)).toBe(`${full}Cost$1.9358`);
  });

  // A time alone could be of any of the days.
  it.each([
    ["timeframe=3-days", "23 Dec 14:00"],
    ["timeframe=custom&from=2026-12-22&to=2026-12-23", "23 Dec 14:00"],
    ["timeframe=custom&from=2026-12-23&to=2026-12-23", "14:00"],
    ["timeframe=day", "14:00"],
  ])("has the date under hourly steps only of more than a day: %s", async (query, name) => {
    await openOn(query, answer(report({ step: "hour", series: hourly(1) })));

    expect(axis("Cost per hour")).toEqual([name]);
    expect(axis("Reply time per hour")).toEqual([name]);
  });

  it.each([
    [150, 240], // narrower than the least, so it's scaled down
    [394, 394], // half of a window of about 1150px
    [1125, 1125], // the whole width of a window of 1440px
  ])("draws a graph in a box %ipx wide as %spx, so that its letters keep their size", async (box, drawn) => {
    widthIs(box);
    await openUsage();

    expect(graph("Cost per day")).toHaveAttribute("viewBox", `0 0 ${drawn} 224`);
  });

  it("names fewer steps under a narrower graph, and none on top of another", async () => {
    widthIs(394);
    // 72 hours: the last step is 3 after the one named before it, which would be too close.
    await openUsage(answer(report({ step: "hour", series: hourly(72) })));

    const places = [...graph("Cost per hour").querySelectorAll('text[text-anchor="middle"]')].map((name) =>
      Number(name.getAttribute("x"))
    );
    expect(places).toHaveLength(5);
    places.slice(1).forEach((place, i) => expect(place - places[i]).toBeGreaterThanOrEqual(75));
  });

  it("leaves out a long name of the last step, which would stick out of the card", async () => {
    widthIs(394);
    // 69 hours: the last one is a fifth name's turn.
    await openUsage(answer(report({ step: "hour", series: hourly(69) })));

    expect(axis("Cost per hour")).toHaveLength(4);
  });

  it("keeps what's pointed at inside the graph, also with few steps", async () => {
    await openUsage(answer(report({ series: [day(26), day(27)] })));

    for (const title of ["Cost per day", "Refused and failed per day"]) {
      const width = Number(graph(title).getAttribute("viewBox")!.split(" ")[2]);
      const sides = [...graph(title).querySelectorAll("rect.step")].flatMap((area) => {
        const left = Number(area.getAttribute("x"));
        return [left, left + Number(area.getAttribute("width"))];
      });
      // 52 is where the grid begins. Beyond the drawing are the menu and the page's edge.
      expect(Math.min(...sides)).toBeGreaterThanOrEqual(52);
      expect(Math.max(...sides)).toBeLessThanOrEqual(width);
    }
  });

  it("can show one failure beside thousands of refusals", async () => {
    await openUsage(answer(report({ series: [day(26, { refused: 5000, failed: 1 }), day(27, { failed: 0 })] })));

    const columns = graph("Refused and failed").querySelectorAll("rect.failed");
    expect(columns).toHaveLength(1);
    expect(Number(columns[0].getAttribute("height"))).toBeGreaterThanOrEqual(2);
  });

  it("lays a column's light only over the column, so that its height stays right", async () => {
    await openUsage();

    for (const column of graph("Refused and failed").querySelectorAll("rect.refused, rect.failed")) {
      const [metal, light] = [column, column.nextElementSibling!].map((rect) =>
        ["x", "y", "width", "height"].map((side) => Number(rect.getAttribute(side)))
      );
      expect(light.filter((_, i) => i % 2)).toEqual(metal.filter((_, i) => i % 2)); // y and height
      expect(light[0]).toBeGreaterThanOrEqual(metal[0]);
      expect(light[0] + light[2]).toBeLessThanOrEqual(metal[0] + metal[2]);
    }
  });

  it("gives a line or a column the colour of its name above the graph", async () => {
    await openUsage();
    const colourOf = (element: Element) => element.closest<HTMLElement>(".toned")!.style.getPropertyValue("--c");
    const named = (title: string) => [...card(title).getAllByText(/^(Refused|Failed|p95|Median)/, { selector: ".key" })];

    const [refused, failed] = named("Refused and failed per day").map(colourOf);
    expect(colourOf(graph("Refused and failed").querySelector("rect.refused")!)).toBe(refused);
    expect(colourOf(graph("Refused and failed").querySelector("rect.failed")!)).toBe(failed);
    const lines = [...graph("Reply time").querySelectorAll(".wire")].map(colourOf);
    expect(lines).toEqual(named("Reply time per day").map(colourOf));
    expect(new Set([refused, failed, ...lines]).size).toBe(4);
  });

  it("uses no id twice, and every paint it names is there", async () => {
    await openUsage();

    const ids = [...document.querySelectorAll("svg [id]")].map((each) => each.id);
    expect(new Set(ids).size).toBe(ids.length);
    const used = [...document.querySelectorAll("svg [fill], svg [stroke]")]
      .flatMap((each) => [each.getAttribute("fill"), each.getAttribute("stroke")])
      .flatMap((paint) => paint?.match(/^url\("#(.+)"\)$/)?.[1] ?? []);
    expect(used.length).toBeGreaterThan(0);
    expect(used.filter((id) => !ids.includes(id))).toEqual([]);
  });

  // A gradient that's measured by the line's own box draws nothing on a flat line, as its box has no height.
  it("measures a line's light by the drawing, so that a flat line is drawn too", async () => {
    await openUsage();

    const lights = document.querySelectorAll('linearGradient[id$="-body"], linearGradient[id$="-core"]');
    expect(lights.length).toBeGreaterThan(0);
    lights.forEach((light) => expect(light).toHaveAttribute("gradientUnits", "userSpaceOnUse"));
  });

  it("numbers the cost's grid right when nothing cost anything", async () => {
    const free = { real_cost: "0", demo_cost: "0" };
    await openUsage(answer(report({ total: { ...TOTAL, ...free }, series: [day(26, free), day(27, free)] })));

    const numbers = [...graph("Cost per day").querySelectorAll('text[text-anchor="end"]')];
    expect(numbers.map((number) => number.textContent)).toEqual(["$0.00", "$0.0002", "$0.0004"]);
  });

  it("keeps the names under a graph few, however many steps it has", async () => {
    await openUsage(answer(report({ step: "hour", series: hourly(300) })));

    expect(axis("Cost per hour").length).toBeLessThanOrEqual(6);
  });
});

describe("Usage page: by model and why", () => {
  it("has a row per model, and the reasons with a capital, the rest as one", async () => {
    const reasons = [
      { status: "refused" as const, reason: "key cancelled", requests: 62 },
      { status: "failed" as const, reason: null, requests: 5 },
      { status: null, reason: null, requests: 30 },
    ];
    await openUsage(answer(report({ reasons })));

    expect(tableOf("By model")).toEqual([["northwind-1 Northwind AI", "551", "9,947", "7,192", "$1.9358", "2.1 s"]]);
    const why = card("Why refused or failed");
    expect(why.getByText("97 requests")).toBeInTheDocument();
    expect(why.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "Key cancelled (refused)62",
      "No reason saved (failed)5",
      "Other reasons30",
    ]);
  });

  it("says one request, not 1 requests", async () => {
    await openUsage(answer(report({ total: { ...TOTAL, refused: 1, failed: 0 } })));

    expect(card("Why refused or failed").getByText("1 request")).toBeInTheDocument();
  });

  it("says when nothing was refused or failed, and when no model was reached", async () => {
    const total = { ...TOTAL, refused: 0, failed: 0 };
    await openUsage(answer(report({ total, reasons: [], models: [] })));

    expect(card("Why refused or failed").getByText("Nothing was refused or failed.")).toBeInTheDocument();
    expect(card("By model").getByText("No request reached a model.")).toBeInTheDocument();
  });
});

describe("Usage page: by app", () => {
  it("has each app's numbers, with its median reply time", async () => {
    await openUsage();

    expect(card("By app").getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual(
      ["App", "Requests", "Tokens in", "Tokens out", "Cost (demo)", "Median reply", "Last request", ""]
    );
    expect(tableOf("By app")[0].slice(0, -1)).toEqual(
      ["PPilot", "648", "9,947", "7,192", "$1.9358", "2.1 s", "22 Dec 23:15"]
    );
  });

  it("marks a deleted app, keeps the gateway's order, and has no link for made-up keys", async () => {
    await openUsage(answer(report({ apps: [row({ id: 3, name: "Old pilot", deleted: true }), PILOT, row(null)] })));

    expect(tableOf("By app").map(([app]) => app)).toEqual(["OOld pilot (deleted)", "PPilot", "?No appunknown key"]);
    const links = card("By app").getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual(
      ["/apps/3?timeframe=month&provider=all", "/apps/7?timeframe=month&provider=all"]
    );
  });

  it("shows 12 apps, then 50 more each time, without asking again", async () => {
    const apps = Array.from({ length: 70 }, (_, i) => row({ id: i + 1, name: `App ${i + 1}`, deleted: false }));
    const fetch = await openUsage(answer(report({ apps })));
    const shown = () => tableOf("By app").length;
    expect(shown()).toBe(12);

    await press("Load more");
    expect(shown()).toBe(62);
    await press("Load more");
    expect(shown()).toBe(70);
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(callsTo(fetch, MONTH)).toHaveLength(1);
  });

  it("opens an app's page from its row", async () => {
    await openUsage();

    await follow("Pilot");

    expect(window.location.pathname).toBe("/apps/7");
    expect(window.location.search).toBe("?timeframe=month&provider=all");
  });

  it.each(["?timeframe=week", "?timeframe=custom&from=2026-11-26&to=2026-11-28"])(
    "opens an app's page on the same timeframe: %s",
    async (query) => {
      await openOn(query.slice(1));
      expect(card("By app").getByRole("link").getAttribute("href")).toBe(`/apps/7${query}&provider=all`);

      // A click anywhere in the row does the same as the link.
      fireEvent.click(card("By app").getByText("648"));
      await pass();

      expect(window.location.pathname + window.location.search).toBe(`/apps/7${query}&provider=all`);
    }
  );
});

describe("Usage page: the timeframe", () => {
  it("keeps the old numbers until another timeframe's are there, then changes all of them", async () => {
    const week = held();
    const total = { ...TOTAL, requests: 12, demo_cost: "0.05" };
    const fewer = report({
      step: "hour",
      total,
      series: [{ ...total, starts_at: new Date(2026, 11, 23, 14).toISOString() }],
      apps: [{ ...PILOT, requests: 12 }],
    });
    gateway({ "/api/me": [answer(ADMIN)], [MONTH]: [answer(report())], [WEEK]: [week.reply] });
    await open("/usage");

    await pickFrom("Timeframe", "1 week");
    expect(window.location.search).toBe("?timeframe=week");
    expect(tile("Requests")[0]).toBe("648");
    expect(card("Cost per day").getByText("$1.9358 in 30 days")).toBeInTheDocument();

    await week.release(answer(fewer));
    expect(tile("Requests")[0]).toBe("12");
    expect(card("Cost per hour").getByText("$0.0500 in 7 days")).toBeInTheDocument();
    expect(heading("Refused and failed per hour")).toBeInTheDocument();
    expect(tableOf("By app")[0][1]).toBe("12");
  });

  it("says when the timeframe has no usage, and another one can still be picked", async () => {
    const nothing = report({ total: { ...TOTAL, requests: 0 }, series: [], apps: [] });
    gateway({ "/api/me": [answer(ADMIN)], [MONTH]: [answer(nothing)], [WEEK]: [answer(report())] });
    await open("/usage");
    expect(heading("No usage in this timeframe")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByText("Tokens")).not.toBeInTheDocument();

    await pickFrom("Timeframe", "1 week");

    expect(tile("Requests")[0]).toBe("648");
  });
});

// The graphs and bars animate with CSS when their elements appear, which jsdom doesn't play. So what's tested is
// when an element is a new one.
describe("Usage page: when the graphs are drawn anew", () => {
  // One of each: the big graph's line, a column, a reason's bar and a tile's small line.
  const drawings = () => [
    graph("Cost|Tokens").querySelector(".wire")!,
    graph("Refused and failed").querySelector("rect.refused")!,
    document.querySelector(".reasons i")!,
    document.querySelector(".tile polyline")!,
  ];
  const OTHERS = report({
    series: [day(26, { demo_cost: "2", requests: 9, refused: 1 }), day(27), day(28)],
    reasons: [{ status: "refused", reason: "key cancelled", requests: 1 }],
  });
  async function openWeek(week: Usage) {
    gateway({ "/api/me": [answer(ADMIN)], [MONTH]: [answer(report())], [WEEK]: [answer(week)] });
    await open("/usage");
    const before = drawings();
    await pickFrom("Timeframe", "1 week");
    return before;
  }

  it("draws them anew for another timeframe's numbers", async () => {
    const before = await openWeek(OTHERS);

    drawings().forEach((drawn, i) => expect(drawn).not.toBe(before[i]));
  });

  it("keeps them when the same numbers come again", async () => {
    const before = await openWeek(report());

    drawings().forEach((drawn, i) => expect(drawn).toBe(before[i]));
  });

  it("keeps them when a graph is pointed at and when the window gets wider", async () => {
    widthIs(600);
    await openUsage();
    const before = drawings();

    pointAt("Cost per day", 1);
    pointAt("Refused and failed per day", 1);
    widthIs(900);
    fireEvent.resize(window);

    expect(graph("Cost per day")).toHaveAttribute("viewBox", "0 0 900 224");
    drawings().forEach((drawn, i) => expect(drawn).toBe(before[i]));
  });

  it("draws only the big graph anew when what it shows is switched", async () => {
    await openUsage();
    const [line, column] = drawings();

    fireEvent.click(screen.getByRole("radio", { name: "Tokens" }));
    await pass();

    expect(drawings()[0]).not.toBe(line);
    expect(drawings()[1]).toBe(column);
  });

  it.each([2, 31])("starts the last of %i columns as late after the first", async (count) => {
    await openUsage(answer(report({ step: "hour", series: hourly(count) })));

    const columns = [...graph("Refused and failed").querySelectorAll<SVGElement>(".rise")];
    const places = columns.map((column) => column.style.getPropertyValue("--at"));
    expect([places.length, places[0], places.at(-1)]).toEqual([count, "0", "1"]);
  });
});

describe("Usage page: who and when", () => {
  it("shows a viewer the same", async () => {
    await openUsage(answer(report()), VIEWER);

    expect(tile("Requests")[0]).toBe("648");
    expect(tableOf("By app")).toHaveLength(1);
  });

  it("shows it's loading, then that the gateway can't be reached, and tries again", async () => {
    const first = held();
    gateway({ "/api/me": [answer(ADMIN)], [MONTH]: [first.reply, unreachable, answer(report())] });
    await open("/usage");
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();

    await first.release(() => new Response("", { status: 502 }));
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    await press("Try again");
    expect(heading("Can't reach the gateway")).toBeInTheDocument();

    await press("Try again");
    expect(tile("Requests")[0]).toBe("648");
  });
});

describe("Usage page: where the timeframe list is", () => {
  const list = () => screen.getByRole("combobox", { name: "Timeframe" });
  // The first thing under the page's head, so before the keyboard or a screen reader gets to any number.
  const firstOfPage = () => list().closest(".usage")!.firstElementChild!.contains(list());

  it.each([
    ["while it loads", () => held().reply],
    ["when it can't be loaded", () => unreachable],
    ["without usage", () => answer(report({ total: { ...TOTAL, requests: 0 }, series: [], apps: [] }))],
    ["with numbers", () => answer(report())],
  ])("is the first row of the page %s", async (_, reply) => {
    await openUsage(reply());

    expect(firstOfPage()).toBe(true);
  });
});

describe("Usage page: the provider", () => {
  const ANTHROPIC = `${MONTH}&provider=anthropic`;
  const NOT_COUNTED = "Requests refused before any provider was called aren't in these numbers.";
  const list = () => screen.getByRole("combobox", { name: "Provider" });
  const its = () => answer(report({ total: { ...TOTAL, requests: 12 } }));

  it("opens on all providers, and asks for the picked one", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [MONTH]: [answer(report())], [ANTHROPIC]: [its()] });
    await open("/usage");
    expect(list()).toHaveTextContent("All providers");
    expect(screen.queryByText(NOT_COUNTED)).not.toBeInTheDocument();

    await pickFrom("Provider", "Anthropic");

    expect(window.location.search).toBe("?provider=anthropic");
    expect(tile("Requests")[0]).toBe("12");
    expect(screen.getByText(NOT_COUNTED)).toBeInTheDocument();
    expect(card("By app").getByRole("link")).toHaveAttribute("href", "/apps/7?timeframe=month&provider=anthropic");
  });

  it("takes it from the address, and keeps the timeframe beside it", async () => {
    await openOn("timeframe=week&provider=openai");

    expect(list()).toHaveTextContent("OpenAI");
    expect(screen.getByRole("combobox", { name: "Timeframe" })).toHaveTextContent("1 week");
    expect(tile("Requests")[0]).toBe("648");
  });

  it("takes a name that's none of them as none", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [MONTH]: [answer(report())] });
    await open("/usage?provider=mistral");

    expect(list()).toHaveTextContent("All providers");
    expect(tile("Requests")[0]).toBe("648");
  });

  it("is still picked when the page is opened again from the menu", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [MONTH]: [answer(report())], [ANTHROPIC]: [its()], "/api/apps": [unreachable] });
    await open("/usage");
    await pickFrom("Provider", "Anthropic");

    await follow("Apps");
    await follow("Usage");

    expect(list()).toHaveTextContent("Anthropic");
    expect(window.location.search).toBe("?provider=anthropic");
  });

  it("says so when the provider has no usage", async () => {
    const nothing = report({ total: { ...TOTAL, requests: 0 }, series: [], apps: [] });
    await openOn("timeframe=month&provider=northwind", answer(nothing));

    expect(heading("No usage in this timeframe")).toBeInTheDocument();
    expect(screen.getByText(NOT_COUNTED)).toBeInTheDocument();
    expect(list()).toHaveTextContent("Northwind AI");
  });
});

describe("Usage page: the change from the period before", () => {
  const under = (label: string) => {
    const [box] = screen.getAllByText(label).flatMap((text) => text.closest<HTMLElement>(".tile") ?? []);
    return box.querySelector(".tile-under")!.textContent;
  };

  it("says in each tile how far it is from the period before, in the Live map's words", async () => {
    // 648 requests after 600, 17,139 tokens after 20,000, $1.9358 after $1.5, 3.9 s after 4.2 s.
    const before = { ...TOTAL, requests: 600, tokens_in: 12000, tokens_out: 8000, demo_cost: "1.5", p95_ms: 4200 };
    await openUsage(answer(report({ before })));

    expect(under("Cost (demo)")).toBe("▲ 29% vs the 30 days before");
    expect(under("Tokens")).toBe("▼ 14% vs the 30 days before");
    expect(under("Requests")).toBe("▲ 8% vs the 30 days before");
    expect(under("Reply time, p95")).toBe("▼ 0.3 s vs the 30 days before");
  });

  it("compares nothing without a period before", async () => {
    await openUsage();

    for (const label of ["Cost (demo)", "Tokens", "Requests", "Reply time, p95"]) expect(under(label)).toBe("");
  });

  it("compares nothing with a cost or a reply time that wasn't there", async () => {
    await openUsage(answer(report({ before: { ...TOTAL, demo_cost: "0", p95_ms: null } })));

    expect(under("Cost (demo)")).toBe("");
    expect(under("Reply time, p95")).toBe("");
    expect(under("Requests")).toBe("0% vs the 30 days before");
  });
});

describe("Usage page: the budgets of all apps", () => {
  const bar = (name: string, more: Partial<BudgetBarOfApp> = {}): BudgetBarOfApp => ({
    app: { id: 7, name },
    provider: "openai",
    monthly_amount: "50.00",
    spent: "20.00",
    reserved: "1.00",
    left: "30.00",
    alert_amount: "5.00",
    runs_out_on: "2027-01-03",
    next_top_up_on: "2027-01-14",
    ...more,
  });
  const bars = (budgets: BudgetBarOfApp[], more = false) => answer({ budgets, more });
  const openWith = async (replies: Record<string, Reply[]>) => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [MONTH]: [answer(report())], ...replies });
    await open("/usage");
    return fetch;
  };

  it("has a bar with the money in words and when it runs out, in the gateway's order", async () => {
    await openWith({
      "/api/usage/budgets?show=12": [
        bars([
          bar("Fast"),
          bar("Safe", { runs_out_on: "2027-02-01" }),
          bar("Quiet", { runs_out_on: null, alert_amount: null }),
          bar("Empty", { left: "0.00" }),
        ]),
      ],
    });

    const money = "$30.00 left · $20.00 spent · $1.00 reserved";
    expect(tableOf("Budget this month").map((cells) => cells.slice(0, 3))).toEqual([
      ["FFastOpenAI", `${money} · alert at $5.00`, "Runs out on 3 Jan 2027"],
      ["SSafeOpenAI", `${money} · alert at $5.00`, "Lasts until the top-up on 14 Jan 2027"],
      ["QQuietOpenAI", `${money} · no alert`, ""],
      ["EEmptyOpenAI", "$0.00 left · $20.00 spent · $1.00 reserved · alert at $5.00", "Nothing left"],
    ]);
    // $29 of $50 is left and free, $1 is reserved, and the alert is at $5.
    const first = card("Budget this month").getAllByRole("row")[1];
    const widths = [...first.querySelectorAll<HTMLElement>(".bar i")].map((part) => Math.round(parseFloat(part.style.width)));
    expect(widths).toEqual([58, 2]);
    expect(first.querySelector<HTMLElement>(".bar u")!.style.left).toBe("10%");
  });

  it("shows 12, and more after Load more", async () => {
    const fetch = await openWith({
      "/api/usage/budgets?show=12": [bars([bar("Pilot")], true)],
      "/api/usage/budgets?show=51": [bars([bar("Pilot"), bar("Other", { app: { id: 8, name: "Other" } })])],
    });

    await press("Load more");

    expect(callsTo(fetch, "/api/usage/budgets?show=51")).toHaveLength(1);
    expect(tableOf("Budget this month")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("is there also when the timeframe has no usage, and opens the app", async () => {
    const empty = report({ total: { ...TOTAL, requests: 0 }, apps: [] });
    await openWith({ [MONTH]: [answer(empty)], "/api/usage/budgets?show=12": [bars([bar("Pilot")])] });

    expect(card("Budget this month").getByRole("link", { name: /Pilot/ })).toHaveAttribute("href", "/apps/7");
  });

  it("is left out without a budget, and says when it can't be asked", async () => {
    await openWith({ "/api/usage/budgets?show=12": [unreachable, bars([])] });

    await press("Try again");

    expect(heading("Budget this month")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });
});

describe("Usage page: Download CSV", () => {
  const csv = (name: string) => () =>
    new Response("App,Requests", { headers: { "Content-Disposition": `attachment; filename="${name}"` } });
  /** What a press saved: each file's name. jsdom has no address for a file, and can't follow one. */
  function savedFiles() {
    URL.createObjectURL = () => "blob:file";
    URL.revokeObjectURL = () => {};
    const saved: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      saved.push(this.download);
    });
    return saved;
  }
  const download = async () => {
    fireEvent.click(card("By app").getByRole("button", { name: "Download CSV" }));
    await pass();
  };
  const openWith = async (replies: Record<string, Reply[]>, path = "/usage") => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [MONTH]: [answer(report())], ...replies });
    await open(path);
    return fetch;
  };

  it("saves the file of the picked timeframe and provider, under the gateway's name for it", async () => {
    const saved = savedFiles();
    await openWith(
      {
        [`${WEEK}&provider=openai`]: [answer(report())],
        "/api/usage.csv?timeframe=week&provider=openai": [csv("usage-a-week.csv")],
      },
      "/usage?timeframe=week&provider=openai"
    );

    await download();

    expect(saved).toEqual(["usage-a-week.csv"]);
  });

  it("saves what the table shows while another timeframe is still loading", async () => {
    const saved = savedFiles();
    const week = held();
    await openWith({ [WEEK]: [week.reply], "/api/usage.csv?timeframe=month": [csv("usage-a-month.csv")] });
    await pickFrom("Timeframe", "1 week");

    await download();

    expect(saved).toEqual(["usage-a-month.csv"]);
  });

  it.each([
    ["a refusal", refused(400, "bad_request", "no such timeframe"), "no such timeframe"],
    ["no answer", unreachable, "Can't reach the gateway"],
  ])("saves nothing and says so after %s", async (_, reply, words) => {
    const saved = savedFiles();
    await openWith({ "/api/usage.csv?timeframe=month": [reply] });

    await download();

    expect(saved).toEqual([]);
    expect(popUps()).toHaveTextContent(words);
  });

  it("saves nothing and shows the login page after the login ended", async () => {
    const saved = savedFiles();
    await openWith({ "/api/usage.csv?timeframe=month": [loggedOut] });

    await download();

    expect(saved).toEqual([]);
    expect(screen.getByRole("button", { name: "Log in" })).toBeInTheDocument();
  });
});
