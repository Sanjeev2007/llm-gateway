// Task 92: the open Live map follows what happens, with a dot for each new request.
import { readFileSync } from "node:fs";
import { act, fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { MapNews } from "../../api";
import {
  ADMIN,
  answer,
  callsTo,
  fakeTimersForEachTest,
  gateway,
  held,
  open,
  pass,
  pickFrom,
  refused,
  unreachable,
  widthIs,
} from "../../test-gateway";

const MAP = "/api/live-map?measure=requests&timeframe=3-days";
const START = "/api/live-map/news";
const news = (last: number, more = "") => `${START}?after=${last}${more}`;

const app = (id: number, name: string, changes = {}) => ({
  id,
  name,
  requests: 3,
  refused: 0,
  failed: 0,
  blocked: null,
  ...changes,
});
const provider = (name: string, label: string, changes = {}) => ({
  name,
  label,
  is_down: false,
  state: "up",
  since: null,
  models: [`${name}-1`],
  mode: null,
  answered: 3,
  failed: 0,
  ...changes,
});
const openai = (changes = {}) => provider("openai", "OpenAI", changes);
const anthropic = (changes = {}) => provider("anthropic", "Anthropic", changes);

const map = (apps: object[] = [app(1, "Pilot"), app(2, "Survey chat")], changes = {}) =>
  answer({
    price_list: "real",
    tiles: { requests_per_minute: null, answered: null, reply_time: null, spent: { amount: "0.00", budget: "0.00" } },
    apps,
    more_blocked: 0,
    other_apps: [],
    gateway: { running: 0, requests: 9, refused: 0, unknown_key: 0 },
    providers: [openai(), anthropic()],
    ...changes,
  });

const done = (code: string, app_id: number | null = 1, changes = {}) => ({
  code,
  app_id,
  providers: ["openai"],
  status: "done",
  ...changes,
});
const UP = { openai: "up", anthropic: "up" };
const told = (last: number, requests: object[] = [], changes: object = {}) =>
  answer({ last, awaited: [], requests, blocked: [], providers: UP, ...changes } satisfies Record<keyof MapNews, unknown>);

const openMap = async (replies: Parameters<typeof gateway>[0], path = "/?bands=requests") => {
  const fetch = gateway({
    "/api/me": [answer(ADMIN)],
    [MAP]: [map()],
    [START]: [told(10)],
    ...replies,
  });
  await open(path);
  return fetch;
};
const asked = (fetch: ReturnType<typeof gateway>) =>
  fetch.mock.calls
    .map(([path]) => String(path))
    .filter((path) => path.startsWith(START))
    .map((path) => path.slice(START.length));

const dots = () => [...document.querySelectorAll<HTMLAnchorElement>(".dot")];
const codes = () => dots().map((dot) => dot.title);
const row = (start: string) => document.querySelector<SVGElement>(`.flow[aria-label^="${start}"]`)!;

// jsdom can't animate. This stands in for the browser's part, and keeps what it was asked for.
interface Started {
  element: Element;
  keyframes: { offset: number; transform?: string; opacity?: number }[];
  duration: number;
  delay: number;
  state: "running" | "paused" | "cancelled";
  onfinish?: () => void;
}
let started: Started[] = [];
const wayOf = (code: string) =>
  started.find(({ element, keyframes }) => (element as HTMLElement).title === code && Array.isArray(keyframes))!;
const redOf = (code: string) =>
  started.find(({ element }) => element.className === "dot-red" && element.closest("a")!.title === code)!;
const pointsOf = (code: string) =>
  wayOf(code).keyframes.map(({ transform }) => transform!.match(/-?[\d.]+(?=px)/g)!.map(Number));
const arrive = (code: string) => act(() => wayOf(code).onfinish!());

beforeEach(() => {
  started = [];
  Element.prototype.animate = function (keyframes, timing) {
    const { duration, delay } = timing as { duration: number; delay: number };
    const animation = {
      element: this,
      keyframes: keyframes as unknown as Started["keyframes"],
      duration,
      delay,
      state: "running" as Started["state"],
      play: () => (animation.state = "running"),
      pause: () => (animation.state = "paused"),
      cancel: () => (animation.state = "cancelled"),
    };
    started.push(animation);
    return animation as unknown as Animation;
  };
  Element.prototype.getAnimations = function () {
    return started.filter(({ element }) => this.contains(element)) as unknown as Animation[];
  };
});
afterEach(() => {
  delete (Element.prototype as Partial<Element>).animate;
  delete (Element.prototype as Partial<Element>).getAnimations;
});

fakeTimersForEachTest(new Date(2026, 11, 27, 12));

describe("the open Live map asks what's new", () => {
  it("every 3 seconds, from where the last answer ended, with the requests that still ran", async () => {
    const fetch = await openMap({
      [news(10)]: [answer({ last: 14, awaited: [12, 13], requests: [], blocked: [], providers: UP })],
      [news(14, "&awaited=12&awaited=13")]: [told(15)],
      [news(15)]: [told(15)],
    });
    expect(asked(fetch)).toEqual([""]);

    await pass(9_000);

    expect(asked(fetch)).toEqual(["", "?after=10", "?after=14&awaited=12&awaited=13", "?after=15"]);
  });

  it("only about the picked provider", async () => {
    const fetch = await openMap(
      {
        [`${MAP}&provider=openai`]: [map()],
        [`${START}?provider=openai`]: [told(10)],
        [news(10, "&provider=openai")]: [told(10)],
      },
      "/?bands=requests&provider=openai"
    );

    await pass(3_000);

    expect(asked(fetch)).toEqual(["?provider=openai", "?after=10&provider=openai"]);
  });

  it("not for a timeframe that has ended", async () => {
    const past = "timeframe=custom&from=2026-12-20&to=2026-12-26";
    const fetch = await openMap({ [`/api/live-map?measure=requests&${past}`]: [map()] }, `/?bands=requests&${past}`);

    await pass(60_000);

    expect(asked(fetch)).toEqual([]);
  });

  it("not in a hidden tab, which then goes on from now, and reads the numbers again", async () => {
    const fetch = await openMap({
      [START]: [told(10), told(500)],
      [news(500)]: [told(501, [done("new")])],
    });
    const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    fireEvent(document, new Event("visibilitychange"));
    await pass(3_600_000);
    expect(asked(fetch)).toEqual([""]);

    hidden.mockReturnValue(false);
    fireEvent(document, new Event("visibilitychange"));
    await pass(2_900);
    expect(asked(fetch)).toEqual(["", ""]);
    expect(dots()).toEqual([]);

    await pass(100);
    expect(codes()).toEqual(["new"]);
    expect(callsTo(fetch, MAP)).toHaveLength(2);
  });

  it("no more after the page was left", async () => {
    const fetch = await openMap({ [news(10)]: [told(10)] });
    fireEvent.click(screen.getByRole("link", { name: "Usage" }));
    await pass(30_000);

    expect(asked(fetch)).toEqual([""]);
  });

  it("keeps the picture without a word while the gateway is away, and goes on where it was after a short time", async () => {
    const fetch = await openMap({ [news(10)]: [unreachable, unreachable, told(11, [done("late")])] });

    await pass(6_000);
    expect(row("Pilot")).toBeInTheDocument();
    expect(document.querySelector('[data-slot="toast"]')).toBeNull();
    await pass(3_000);

    expect(codes()).toEqual(["late"]);
    expect(callsTo(fetch, MAP)).toHaveLength(1);
  });

  it("goes on from now after a long silence, without playing back what was missed", async () => {
    const fetch = await openMap({
      [START]: [told(10), told(90)],
      [news(10)]: [unreachable],
      [news(90)]: [told(90)],
    });

    await pass(18_000);

    expect([...new Set(asked(fetch).slice(1))]).toEqual(["?after=10", "", "?after=90"]);
    expect(dots()).toEqual([]);
    expect(callsTo(fetch, MAP)).toHaveLength(2); // its numbers have what was missed
  });

  it("one question at a time, 3 seconds after the answer before", async () => {
    const slow = held();
    const fetch = await openMap({ [news(10)]: [slow.reply], [news(12)]: [told(12)] });
    await pass(9_000);
    expect(asked(fetch)).toEqual(["", "?after=10"]);

    await slow.release(told(12, [done("a"), done("b")]));
    expect(codes()).toEqual(["a", "b"]);
    await pass(2_900);
    expect(asked(fetch)).toHaveLength(2);
    await pass(100);

    expect(asked(fetch)).toEqual(["", "?after=10", "?after=12"]);
    expect(codes()).toEqual(["a", "b"]);
  });

  it("again when an answer takes more than 10 seconds, and stops waiting for that one", async () => {
    const fetch = await openMap({ [news(10)]: [told(10)] });
    const real = fetch.getMockImplementation()!;
    // As the browser does it: a question that's called off fails.
    fetch.mockImplementation((path, init) =>
      String(path) === news(10)
        ? new Promise((_, fail) => init!.signal!.addEventListener("abort", () => fail(new Error("called off"))))
        : real(path, init)
    );
    await pass(12_900);
    expect(asked(fetch)).toEqual(["", "?after=10"]);

    await pass(3_100);

    expect(asked(fetch)).toEqual(["", "?after=10", ""]);
    expect(document.querySelector('[data-slot="toast"]')).toBeNull();
  });

  it("calls its question off when the page is left", async () => {
    const fetch = await openMap({ [news(10)]: [held().reply] });
    await pass(3_000);
    const { signal } = fetch.mock.calls.find(([path]) => path === news(10))![1]!;
    expect(signal!.aborted).toBe(false);

    fireEvent.click(screen.getByRole("link", { name: "Usage" }));
    await pass();

    expect(signal!.aborted).toBe(true);
  });
});

const isByItself = ([, init]: Parameters<typeof fetch>) => "Asked-By-Itself" in (init!.headers ?? {});

describe("the Live map's numbers follow", () => {
  const more = map([app(1, "Pilot", { requests: 40 }), app(2, "Survey chat")]);
  const strips = () => [...document.querySelectorAll(".strip")];

  it("when something new came, at most every 15 seconds and after the dots, and not without news", async () => {
    let last = 10;
    const fetch = await openMap({ [MAP]: [map(), more] });
    const real = fetch.getMockImplementation()!;
    let isBusy = true;
    fetch.mockImplementation(async (path, init) =>
      String(path).startsWith(`${START}?`) ? told(++last, isBusy ? [done(`r${last}`)] : [])() : real(path, init)
    );

    await pass(14_900);
    expect(callsTo(fetch, MAP)).toHaveLength(1);
    await pass(3_000);
    expect(callsTo(fetch, MAP)).toHaveLength(2);
    expect(row("Pilot")).toHaveAttribute("aria-label", expect.stringContaining("40 requests"));
    await pass(11_900);
    expect(callsTo(fetch, MAP)).toHaveLength(2);

    isBusy = false;
    await pass(6_000);
    const read = callsTo(fetch, MAP).length;
    await pass(120_000);
    expect(callsTo(fetch, MAP)).toHaveLength(read);
  });

  it("without drawing the bands anew, or losing the focus, the light and an open box", async () => {
    const few = map([app(1, "Pilot", { requests: 40 }), app(2, "Survey chat", { requests: 40 })]);
    await openMap({
      [MAP]: [few, map([app(1, "Pilot", { requests: 41 }), app(2, "Survey chat", { requests: 40 })])],
      [news(10)]: [told(11, [done("a")])],
      [news(11)]: [told(11)],
      "/api/providers": [answer({ providers: [openai(), anthropic()] })],
    });
    const bands = () => [...document.querySelectorAll(".sweep")];
    const [drawn, light, focused] = [bands(), strips(), row("Survey chat")];
    fireEvent.click(screen.getByRole("button", { name: /^OpenAI,/ }));
    await pass();
    act(() => focused.focus());

    await pass(21_000);

    expect(row("Pilot")).toHaveAttribute("aria-label", expect.stringContaining("41 requests"));
    bands().forEach((band, i) => expect(band).toBe(drawn[i]));
    strips().forEach((strip, i) => expect(strip).toBe(light[i]));
    expect(row("Survey chat")).toBe(focused);
    expect(document.activeElement).toBe(focused);
  });

  it("starts all the light again when a band gets thick enough for a new part of it, so that it moves together", async () => {
    await openMap({ [MAP]: [map(), more], [news(10)]: [told(11, [done("a")])], [news(11)]: [told(11)] });
    const before = strips();

    await pass(21_000);

    expect(strips().length).toBeGreaterThan(before.length);
    expect(strips().filter((strip) => before.includes(strip))).toEqual([]);
  });

  it("quietly tries again when they can't be read", async () => {
    const fetch = await openMap({
      [MAP]: [map(), unreachable, more],
      [news(10)]: [told(11, [done("a")])],
      [news(11)]: [told(11)],
    });

    await pass(21_000);
    expect(callsTo(fetch, MAP)).toHaveLength(2);
    expect(document.querySelector('[data-slot="toast"]')).toBeNull();
    expect(row("Pilot")).toHaveAttribute("aria-label", expect.stringContaining("3 requests"));
    await pass(18_000);

    expect(row("Pilot")).toHaveAttribute("aria-label", expect.stringContaining("40 requests"));
  });

  it("shows a changed state and a blocked app at once, and reads the rest later", async () => {
    const changes = {
      blocked: [
        { app_id: 2, reason: "over budget for OpenAI" },
        { app_id: 77, reason: "no budget for OpenAI" },
      ],
      providers: { openai: "failing", anthropic: "down" },
    };
    const fetch = await openMap({ [news(10)]: [told(10, [], changes)] });
    const drawn = [...document.querySelectorAll(".sweep")];

    await pass(3_000);

    expect(row("Survey chat")).toHaveAttribute("aria-label", expect.stringContaining("Blocked: over budget for OpenAI"));
    expect(row("OpenAI,")).toHaveAttribute("aria-label", expect.stringContaining("Failing"));
    expect(row("Anthropic,")).toHaveAttribute("aria-label", expect.stringContaining("Marked down"));
    expect(screen.getByText("and 1 more blocked app")).toBeInTheDocument();
    expect([...document.querySelectorAll(".sweep")]).toEqual(drawn);
    expect(callsTo(fetch, MAP)).toHaveLength(1);
    await pass(18_000);
    expect(callsTo(fetch, MAP).length).toBeGreaterThan(1);
  });

  it("offers Mark up for a provider that went down meanwhile", async () => {
    await openMap({
      [news(10)]: [told(10, [], { providers: { openai: "down", anthropic: "up" } })],
      "/api/providers": [answer({ providers: [openai({ is_down: true }), anthropic()] })],
    });
    await pass(3_000);

    fireEvent.click(screen.getByRole("button", { name: /^OpenAI,/ }));
    await pass();

    expect(screen.getByRole("button", { name: "Mark up" })).toBeInTheDocument();
  });

  it("without counting as using the dashboard, which opening the page and picking something do", async () => {
    const none = [map([], { providers: [openai()] })];
    const [ALL, ONE] = [`${MAP}&provider=openai`, "/api/live-map?measure=requests&timeframe=day&provider=openai"];
    const fetch = await openMap(
      {
        [ALL]: none,
        [ONE]: none,
        "/api/apps": [answer({ apps: [{ id: 1, name: "Pilot", status: "active" }], more: false })],
        [news(10, "&provider=openai")]: [told(11, [done("a")])],
        [news(11, "&provider=openai")]: [told(11)],
        [`${START}?provider=openai`]: [told(10)],
      },
      "/?bands=requests&provider=openai"
    );
    await pass(21_000);
    // The map of one provider without an app also asks for the apps.
    expect(callsTo(fetch, ALL).map(isByItself)).toEqual([false, true]);
    expect(callsTo(fetch, "/api/apps").map(isByItself)).toEqual([false, true]);

    await pickFrom("Timeframe", "1 day");

    expect(callsTo(fetch, ONE).map(isByItself)).toEqual([false]);
  });

  it("also for what came while the map was still on its way", async () => {
    const slow = held();
    const fetch = await openMap({
      [MAP]: [slow.reply, more],
      [news(10)]: [told(11, [done("a")])],
      [news(11)]: [told(11)],
    });
    await pass(3_000);
    await slow.release(map());
    expect(row("Pilot")).toHaveAttribute("aria-label", expect.stringContaining("3 requests"));

    await pass(18_000);

    expect(callsTo(fetch, MAP)).toHaveLength(2);
    expect(row("Pilot")).toHaveAttribute("aria-label", expect.stringContaining("40 requests"));
  });

  it("again for what came while they were being read", async () => {
    const slow = held();
    const fetch = await openMap({
      [MAP]: [map(), slow.reply, more],
      [news(10)]: [told(11, [done("a")])],
      [news(11)]: [told(11), told(11), told(11), told(11), told(12, [done("b")])],
      [news(12)]: [told(12)],
    });
    await pass(18_000);
    expect(codes()).toEqual(["a", "b"]);
    await slow.release(map());

    await pass(18_000);

    expect(callsTo(fetch, MAP)).toHaveLength(3);
  });

  it("ends a block that's over", async () => {
    await openMap({
      [MAP]: [map([app(1, "Pilot", { blocked: "over budget for OpenAI" })])],
      [news(10)]: [told(10)],
    });

    await pass(3_000);

    expect(row("Pilot")).toHaveAttribute("aria-label", expect.not.stringContaining("Blocked"));
  });
});

describe("a new request's dot", () => {
  const openWith = async (requests: object[], replies = {}, path?: string) => {
    widthIs(1131);
    const fetch = await openMap({ [news(10)]: [told(11, requests)], [news(11)]: [told(11)], ...replies }, path);
    await pass(3_000);
    return fetch;
  };
  // The columns at the mockup's width: where bands start, where the bar begins, and where they end.
  const [STARTS, GATEWAY, ENDS] = [340, 600, 850];
  const endOf = (code: string) => pointsOf(code).at(-1)!;
  const middleOfRow = (start: string) => {
    const words = row(start).querySelector("foreignObject")!;
    return Number(words.getAttribute("y")) + (words.querySelector(".map-end") ? 16 : 9.5);
  };

  it("runs from its app through the gateway to its provider, in about 1.5 seconds, always onwards", async () => {
    await openWith([done("a", 2, { providers: ["anthropic"] })]);

    const points = pointsOf("a");
    expect(points[0]).toEqual([STARTS, middleOfRow("Survey chat")]);
    expect(endOf("a")).toEqual([ENDS, middleOfRow("Anthropic,")]);
    points.forEach(([x], i) => i && expect(x).toBeGreaterThanOrEqual(points[i - 1][0]));
    const { keyframes, duration } = wayOf("a");
    const arrives = keyframes.find((_, i) => points[i][0] === ENDS)!.offset * duration;
    expect(arrives).toBeGreaterThan(1_000);
    expect(arrives).toBeLessThan(1_900);
    expect(redOf("a").keyframes.every(({ opacity }) => opacity === 0)).toBe(true);
    expect(wayOf("a").keyframes.at(-1)!.offset).toBe(1);
  });

  it("is a link with the request's name, which opens it, and isn't in the Tab key's way", async () => {
    await openWith([done("pilot_20261227_120000_8f3k")], {
      "/api/requests/pilot_20261227_120000_8f3k": [refused(404, "not_found", "No such request")],
    });

    const link = screen.getByRole("link", { name: "pilot_20261227_120000_8f3k" });
    expect(link).toHaveAttribute("tabindex", "-1");
    fireEvent.click(link);
    await pass();

    expect(window.location.pathname).toBe("/requests/pilot_20261227_120000_8f3k");
  });

  it("waits under the mouse, with its app's band pointed at, and then goes on", async () => {
    await openWith([done("a")]);

    fireEvent.pointerEnter(dots()[0]);
    expect([wayOf("a").state, redOf("a").state]).toEqual(["paused", "paused"]);
    expect(row("Pilot")).toHaveClass("hit");
    fireEvent.pointerLeave(dots()[0]);

    expect([wayOf("a").state, redOf("a").state]).toEqual(["running", "running"]);
    expect(row("Pilot")).not.toHaveClass("hit");
  });

  it("isn't taken away by newer ones while it's under the mouse, and isn't in the mouse's way before it starts", async () => {
    await openWith(["a", "b", "c", "d", "e"].map((code) => done(code)), {
      [news(11)]: [told(13, ["f", "g"].map((code) => done(code)))],
      [news(13)]: [told(16, ["h", "i", "j", "k", "l"].map((code) => done(code)))],
      [news(16)]: [told(16)],
    });
    expect(dots().map((dot) => dot.style.pointerEvents)).toEqual(["", "", "", "", ""]);
    await pass(130);
    expect(dots().map((dot) => dot.style.pointerEvents)).toEqual(["auto", "auto", "", "", ""]);

    fireEvent.pointerEnter(dots()[0]);
    await pass(3_000);
    expect(codes()).toEqual(["a", "d", "e", "f", "g"]);
    await pass(3_000);
    expect(codes()).toEqual(["a", "i", "j", "k", "l"]);

    fireEvent.pointerLeave(dots()[0]);
    arrive("a");
    expect(codes()).toEqual(["i", "j", "k", "l"]);
  });

  it("no longer points at its app's band once it's gone", async () => {
    await openWith([done("a")]);
    fireEvent.pointerEnter(dots()[0]);
    expect(row("Pilot")).toHaveClass("hit");

    arrive("a");

    expect(row("Pilot")).not.toHaveClass("hit");
  });

  it.each([760, 1131, 1216])("has arrived before the bands can change, on a map %ipx wide", async (width) => {
    const northwind = provider("northwind", "Northwind AI");
    const apps = Array.from({ length: 20 }, (_, i) => app(i + 1, `App ${i + 1}`));
    const late = { providers: ["openai", "northwind"] };
    widthIs(width);
    await openMap({
      [MAP]: [map(apps, { providers: [openai({ failed: 3 }), anthropic({ failed: 3 }), northwind] })],
      [news(10)]: [told(11, [1, 2, 3, 20, 1].map((id, i) => done(`r${i}`, id, late)))],
    });
    await pass(3_000);

    const ends = codes().map((code) => wayOf(code).delay + wayOf(code).duration);
    expect(Math.max(...ends)).toBeLessThan(3_000);
  });

  it("is gone when it has arrived", async () => {
    await openWith([done("a"), done("b")]);

    arrive("a");

    expect(codes()).toEqual(["b"]);
  });

  it("turns red at the provider that failed, and goes on to the one that answered", async () => {
    await openWith([done("a", 1, { providers: ["openai", "anthropic"] })]);

    const points = pointsOf("a");
    const first = points.findIndex(([x, y]) => x === ENDS && y === middleOfRow("OpenAI,"));
    expect(first).toBeGreaterThan(0);
    expect(endOf("a")).toEqual([ENDS, middleOfRow("Anthropic,")]);
    const reds = redOf("a").keyframes;
    expect(reds.map(({ opacity }) => opacity)).toEqual([0, 0, 1, 1, 0, 0]);
    expect(reds[1].offset).toBeCloseTo(wayOf("a").keyframes[first].offset);
  });

  it("stays red when every provider failed", async () => {
    await openWith([done("a", 1, { providers: ["openai", "anthropic"], status: "failed" })]);

    expect(redOf("a").keyframes.at(-1)).toEqual({ offset: 1, opacity: 1 });
  });

  it("stops at the gateway, red, when it was refused", async () => {
    await openWith([done("a", 1, { providers: [], status: "refused" })]);

    expect(endOf("a")[0]).toBeGreaterThan(GATEWAY);
    expect(endOf("a")[0]).toBeLessThan(GATEWAY + 96 / 2);
    expect(redOf("a").keyframes.at(-1)).toEqual({ offset: 1, opacity: 1 });
  });

  it("runs in the band of the other apps when its app isn't drawn", async () => {
    const other_apps = [{ id: 99, requests: 5, refused: 0, failed: 0 }];
    await openWith([done("a", 99)], { [MAP]: [map(undefined, { other_apps })] });

    expect(pointsOf("a")[0]).toEqual([STARTS, middleOfRow("1 other busy app")]);
  });

  it.each([
    ["an app without a band, when there are no others either", 99, ["openai"], "done"],
    ["an unknown key without a row", null, [], "refused"],
  ])("starts in the gateway for %s", async (_, app_id, providers, status) => {
    await openWith([done("a", app_id, { providers, status })]);

    expect(pointsOf("a")[0][0]).toBeGreaterThan(GATEWAY);
    expect(pointsOf("a").flat().every(Number.isFinite)).toBe(true);
  });

  it("runs from the unknown keys' row", async () => {
    await openWith([done("a", null, { providers: [], status: "refused" })], {
      [MAP]: [map(undefined, { gateway: { running: 0, requests: 9, refused: 3, unknown_key: 3 } })],
    });

    expect(pointsOf("a")[0]).toEqual([STARTS, middleOfRow("Unknown key")]);
  });

  it("goes only to the provider the map is about", async () => {
    await openWith(
      [],
      {
        [`${MAP}&provider=openai`]: [map(undefined, { providers: [openai()] })],
        [`${START}?provider=openai`]: [told(10)],
        [news(10, "&provider=openai")]: [told(11, [done("a", 1, { providers: ["openai", "anthropic"] })])],
      },
      "/?bands=requests&provider=openai"
    );

    expect(endOf("a")).toEqual([ENDS, middleOfRow("OpenAI,")]);
    expect(redOf("a").keyframes.at(-1)).toEqual({ offset: 1, opacity: 1 }); // it was answered elsewhere
  });

  it("is one of 5 at most, the newest, and each starts a little after the one before", async () => {
    const four = ["a", "b", "c", "d"];
    await openWith(four.map((code) => done(code)), {
      [news(11)]: [told(13, [done("e"), done("f")])],
      [news(13)]: [told(13)],
    });
    expect(four.map((code) => wayOf(code).delay)).toEqual([0, 120, 240, 360]);

    await pass(3_000);

    expect(codes()).toEqual(["b", "c", "d", "e", "f"]);
  });

  it("stays on its way, with its colour and rows, when the map changes under it", async () => {
    await openWith([done("a", 2)], {
      [news(11)]: [told(11)],
      [MAP]: [map(), map([app(7, "Busy", { requests: 90 }), app(1, "Pilot"), app(2, "Survey chat")])],
    });
    const [count, way, colour] = [started.length, wayOf("a"), dots()[0].getAttribute("style")];

    await pass(15_000);

    expect(row("Busy")).toBeInTheDocument();
    expect(dots()[0]).toHaveAttribute("style", colour + " pointer-events: auto;");
    expect([...document.querySelectorAll(".passed")]).toEqual([row("Survey chat"), row("OpenAI,")]);

    expect(started).toHaveLength(count);
    expect(way.state).toBe("running");
  });

  it("isn't drawn on another map than it came for", async () => {
    await openWith([done("a")], { "/api/live-map?measure=requests&timeframe=day": [map()] });

    await pickFrom("Timeframe", "1 day");

    expect(dots()).toEqual([]);
  });

  it("lights up the rows it passes instead when less motion is asked for", async () => {
    await openWith([done("a", 1, { providers: ["openai"] })]);

    const passed = [...document.querySelectorAll(".passed")];
    expect(passed).toEqual([row("Pilot"), row("OpenAI,")]);
    arrive("a");
    expect(document.querySelectorAll(".passed")).toHaveLength(0);
    // jsdom knows no media queries, so this reads the rule itself.
    const css = readFileSync("src/pages/live-map/bands.css", "utf8");
    expect(css).toMatch(/@media \(prefers-reduced-motion: reduce\) \{[^@]*\.dot \{\s*display: none;[^@]*\.passed \.shine \{\s*opacity: 1;/);
  });
});
