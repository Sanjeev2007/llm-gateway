import { act, fireEvent, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  columns,
  done,
  fakeTimersForEachTest,
  followInMenu,
  gateway,
  heading,
  held,
  open,
  pass,
  press,
  refused,
  type,
  unreachable,
  type Reply,
} from "../test-gateway";

const app = (id: number, name: string, changes = {}) => ({
  id,
  name,
  status: "active",
  key_start: "gw_8f3k…",
  key_state: "working",
  developers: 2,
  found_by_developers: [],
  requests_7d: 1284,
  spent: "18.42",
  last_used: "2026-12-23T11:58:00Z",
  ...changes,
});
const APPS = [
  app(1, "Survey chat"),
  app(2, "Report writer", { status: "unused", key_start: null, key_state: "cancelled" }),
  app(3, "Summariser", { key_start: null, key_state: "none", developers: 0, requests_7d: 0, last_used: null }),
  app(4, "Locked away", { key_start: null }),
  app(5, "Old pilot", { status: "deleted", key_start: null, key_state: "cancelled" }),
];
const list = (apps: object[], changes = {}) => ({ price_list: "real", apps, more: false, ...changes });
const LIST = list(APPS);
const NAMES = "/api/apps/search";
// "app 001" and on, with these ids.
const many = (first: number, last: number, changes = {}) =>
  Array.from({ length: last - first + 1 }, (_, i) => app(first + i, `app ${String(first + i).padStart(3, "0")}`, changes));

const rows = () => screen.getAllByRole("row").slice(1);
const texts = () => rows().map((row) => [...row.querySelectorAll("td")].map((cell) => cell.textContent));
const names = () => rows().map((row) => row.querySelector("b")?.textContent);
const box = () => screen.getByRole("textbox", { name: "Search apps" });
const noMatch = () => screen.queryByRole("cell", { name: /^No apps match/ });
const HINT = "No apps match. Press Enter to search the keys.";
const bodies = (fetch: ReturnType<typeof gateway>, path: string) => callsTo(fetch, path).map(([, init]) => init?.body);

fakeTimersForEachTest(new Date("2026-12-23T12:00:00Z"));

describe("the Apps page", () => {
  it("shows every app with its key, status, developers, requests, spending and last use", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)] });

    await open("/apps");

    expect(columns()).toEqual([
      "App",
      "Status",
      "Developers",
      "Requests (7 d)",
      "Spent this month",
      "Last used",
      "",
    ]);
    expect(texts().map((cells) => cells.slice(0, 6))).toEqual([
      ["SSurvey chatgw_8f3k…", "Active", "2", "1,284", "$18.42", "2 min ago"],
      ["RReport writerkey cancelled", "Unused 3 months", "2", "1,284", "$18.42", "2 min ago"],
      ["SSummariserno key yet", "Active", "0", "0", "$18.42", "never"],
      ["LLocked away—", "Active", "2", "1,284", "$18.42", "2 min ago"],
      ["OOld pilotkey cancelled", "Deleted", "2", "1,284", "$18.42", "2 min ago"],
    ]);
    expect(screen.getAllByText("Active")[0]).toHaveClass("pill", "ok");
    expect(screen.getByText("Unused 3 months")).toHaveClass("pill", "warn");
    expect(screen.getByText("Deleted")).toHaveClass("pill", "bad");
    expect(rows()[4]).toHaveClass("faint");
    expect(screen.getByRole("link", { name: /Survey chat/ })).toHaveAttribute("href", "/apps/1");
    expect(screen.queryByText("Demo prices")).not.toBeInTheDocument();
  });

  it("says Demo prices when that list is in use", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer({ ...LIST, price_list: "demo" })] });

    await open("/apps");

    expect(screen.getByText("Demo prices")).toBeInTheDocument();
  });

  it("asks the gateway half a second after typing stops, and shows all again when the box is emptied", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [answer(list([APPS[1], APPS[2]])), answer(list([]))],
    });
    await open("/apps");

    type("Search apps", " ri ");
    await pass(499);
    expect(callsTo(fetch, NAMES)).toEqual([]);
    await pass(1);

    expect(bodies(fetch, NAMES)).toEqual(['{"search":"ri"}']);
    expect(names()).toEqual(["Report writer", "Summariser"]);
    expect(window.location.href).not.toContain("ri");

    type("Search apps", "nothing like it");
    await pass(500);
    expect(noMatch()).toBeInTheDocument();
    expect(box()).toHaveValue("nothing like it");

    type("Search apps", "");
    await pass();
    expect(names()).toHaveLength(5);
  });

  it("drops the late answer to an older text", async () => {
    const older = held();
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [older.reply, answer(list([APPS[2]]))],
    });
    await open("/apps");
    type("Search apps", "r");
    await pass(500);
    type("Search apps", "summ");
    await pass(500);

    await older.release(answer(list([])));

    expect(names()).toEqual(["Summariser"]);
  });

  it("keeps the box and its text when a search can't be answered, and says nothing matches only once it is", async () => {
    const again = held();
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [unreachable, again.reply],
    });
    await open("/apps");
    type("Search apps", "summ");
    await pass(500);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(box()).toHaveValue("summ");

    await press("Try again");
    await again.release(answer(list([APPS[2]])));

    expect(box()).toHaveValue("summ");
    expect(names()).toEqual(["Summariser"]);
  });

  it.each([
    [ADMIN, "Name, developer, key, or Status:unused", 1],
    [VIEWER, "Name, developer, or Status:unused", 0],
  ])("lists the same apps for $role, with the search box and buttons that fit", async (me, placeholder, buttons) => {
    gateway({ "/api/me": [answer(me)], "/api/apps": [answer(LIST)] });

    await open("/apps");

    expect(names()).toEqual(APPS.map((listed) => listed.name));
    expect(screen.getByRole("textbox", { name: "Search apps" })).toHaveAttribute("placeholder", placeholder);
    expect(screen.queryAllByRole("button", { name: "New app" })).toHaveLength(buttons);
  });

  it.each([
    [ADMIN, "Key:8f3k Status:unused", ["Key:", "Status:"]],
    [VIEWER, "key:8f3k Status:unused", ["Status:"]],
  ])("shows a $role the field words that the search knows", async (me, shown, boxes) => {
    gateway({ "/api/me": [answer(me)], "/api/apps": [answer(LIST)], [NAMES]: [answer(list([]))] });
    await open("/apps");

    fireEvent.input(box(), { target: { value: "key:8f3k status:unused" } });
    await pass(50);

    expect(box()).toHaveValue(shown);
    expect([...document.querySelectorAll(".field-words mark")].map((mark) => mark.textContent)).toEqual(boxes);
  });

  it("opens the app's page from its row", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)] });
    await open("/apps");

    fireEvent.click(screen.getByText("Unused 3 months"));
    await pass();

    expect(window.location.pathname).toBe("/apps/2");
  });

  it.each([
    [ADMIN, 2, "Add an app to give it a key, limits and a budget."], // in the page's head, and in the empty box
    [VIEWER, 0, "Apps show up here once an admin adds them."],
  ])("says when there are no apps yet, to $role", async (me, buttons, words) => {
    gateway({ "/api/me": [answer(me)], "/api/apps": [answer(list([], { price_list: "demo" }))] });

    await open("/apps");

    expect(heading("No apps yet")).toBeInTheDocument();
    expect(screen.getByText(words)).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryAllByRole("button", { name: "New app" })).toHaveLength(buttons);
  });

  it("shows loading, then the error, and Try again loads the list", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [unreachable, answer(LIST)] });

    await open("/apps");
    await press("Try again");

    expect(names()).toHaveLength(5);
  });
});

describe("the developers a row was found by", () => {
  const omar = { found_by_developers: ["Omar Farouk"] };
  const both = { found_by_developers: ["Omar Farouk", "Omar Garcia"], key_state: "none", key_start: null };
  const lines = () => rows().map((row) => row.querySelector(".sub")?.textContent);

  it("are named before the key, only on the rows a developer found", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [answer(list([app(1, "Survey chat", omar), app(2, "Pilot", both), app(3, "Omar's app")]))],
    });
    await open("/apps");

    type("Search apps", "omar");
    await pass(500);

    expect(lines()).toEqual([
      "Developer: Omar Farouk · gw_8f3k…",
      "Developers: Omar Farouk, Omar Garcia · no key yet",
      "gw_8f3k…",
    ]);
    expect(screen.getByRole("link", { name: /Developer: Omar Farouk/ })).toHaveAttribute("href", "/apps/1");
  });

  it("are named on the rows Load more adds", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [answer(list(many(1, 50), { more: true })), answer(list(many(51, 51, omar)))],
    });
    await open("/apps");
    type("Search apps", "omar");
    await pass(500);

    await press("Load more");

    expect(lines().at(-1)).toBe("Developer: Omar Farouk · gw_8f3k…");
  });
});

describe("Load more on the Apps page", () => {
  const first = list(many(1, 50), { more: true });

  it("adds the next 50 behind the ones shown", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(first)],
      "/api/apps?after=50": [answer(list(many(51, 60)))],
    });
    await open("/apps");

    await press("Load more");

    expect(names()).toEqual(many(1, 60).map((row) => row.name));
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(callsTo(fetch, "/api/apps?after=50")).toHaveLength(1);
  });

  it("asks for more of a search with the text in the body", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [answer(first), answer(list(many(51, 52)))],
    });
    await open("/apps");
    type("Search apps", "app");
    await pass(500);

    await press("Load more");

    expect(bodies(fetch, NAMES)).toEqual(['{"search":"app"}', '{"search":"app","after":50}']);
    expect(names()).toHaveLength(52);
  });

  it("shows an app once when it comes again because it was renamed meanwhile", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(first)],
      "/api/apps?after=50": [answer(list([app(2, "app 050 b"), app(51, "app 051")]))],
    });
    await open("/apps");

    await press("Load more");

    expect(names()).toHaveLength(51);
    expect(names().slice(-2)).toEqual(["app 050 b", "app 051"]);
  });
});

describe("sorting the Apps page", () => {
  const SPENT = "/api/apps?sort=spent&order=desc";
  const head = (name: string) => screen.getByRole("columnheader", { name });
  const sorted = () =>
    screen.getAllByRole("columnheader").flatMap((cell) => {
      const way = cell.getAttribute("aria-sort");
      return way ? [`${cell.textContent} ${way}`] : [];
    });

  it.each([
    ["Developers", "developers"],
    ["Requests (7 d)", "requests"],
    ["Spent this month", "spent"],
    ["Last used", "last_used"],
  ])("by %s asks the gateway for the most first, and another click turns it round", async (name, sort) => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [`/api/apps?sort=${sort}&order=desc`]: [answer(list([APPS[2], APPS[0]]))],
      [`/api/apps?sort=${sort}&order=asc`]: [answer(list([APPS[0], APPS[2]]))],
    });
    await open("/apps");
    expect(sorted()).toEqual(["App ascending"]);
    expect(document.querySelectorAll("th svg")).toHaveLength(1);

    await press(name);
    expect(names()).toEqual(["Summariser", "Survey chat"]);
    expect(sorted()).toEqual([`${name} descending`]);
    expect(head(name).querySelector("svg")).toBeInTheDocument();
    expect(document.querySelectorAll("th svg")).toHaveLength(1);

    await press(name);
    expect(names()).toEqual(["Survey chat", "Summariser"]);
    expect(sorted()).toEqual([`${name} ascending`]);
  });

  it("goes back to the names by App, and from Z by another click", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [SPENT]: [answer(list([APPS[1]]))],
      "/api/apps?sort=name&order=desc": [answer(list([APPS[3], APPS[0]]))],
    });
    await open("/apps");
    await press("Spent this month");

    await press("App");
    expect(names()).toHaveLength(5);
    expect(sorted()).toEqual(["App ascending"]);
    expect(callsTo(fetch, "/api/apps")).toHaveLength(2);

    await press("App");
    expect(names()).toEqual(["Locked away", "Survey chat"]);
    expect(sorted()).toEqual(["App descending"]);
  });

  it("can't be done by the status", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)] });

    await open("/apps");

    expect(head("Status").querySelector("button")).toBeNull();
  });

  it("starts at the first page again, and Load more goes on in the same order", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(list(many(1, 50), { more: true }))],
      "/api/apps?after=50": [answer(list(many(51, 60)))],
      [SPENT]: [answer(list(many(201, 250), { more: true }))],
      [`${SPENT}&after=250`]: [answer(list(many(251, 253)))],
    });
    await open("/apps");
    await press("Load more");

    await press("Spent this month");
    expect(names()).toEqual(many(201, 250).map((row) => row.name));
    await press("Load more");

    expect(names()).toEqual(many(201, 253).map((row) => row.name));
  });

  it("works together with a search", async () => {
    const searched = `${NAMES}?sort=spent&order=desc`;
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [answer(list([APPS[0], APPS[1]]))],
      [searched]: [answer(list([APPS[1], APPS[0]]))],
    });
    await open("/apps");
    type("Search apps", "r");
    await pass(500);

    await press("Spent this month");

    expect(bodies(fetch, searched)).toEqual(['{"search":"r"}']);
    expect(names()).toEqual(["Report writer", "Survey chat"]);
    expect(box()).toHaveValue("r");
  });

  it("sorts the apps found by a key too, without another look at their keys", async () => {
    const spent = [
      app(1, "Alpha", { spent: "2.00" }),
      app(2, "Beta", { spent: "10.00" }),
      app(3, "Gamma", { spent: "2.00" }),
      app(4, "Old", { spent: "99.00", status: "deleted" }),
    ];
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [answer(list([]))],
      [`${NAMES}?sort=spent&order=desc`]: [answer(list([]))],
      [`${NAMES}?sort=spent&order=asc`]: [answer(list([]))],
      "/api/keys/search": [answer({ matches: spent.map(({ id }) => ({ app_id: id, cancelled: false })), apps: spent })],
    });
    const found = () => rows().map((row) => row.querySelector("b > span")?.textContent);
    await open("/apps");
    type("Search apps", "8f3k");
    fireEvent.submit(box());
    await pass();
    expect(found()).toEqual(["Alpha", "Beta", "Gamma", "Old"]);

    await press("Spent this month");
    expect(found()).toEqual(["Beta", "Alpha", "Gamma", "Old"]);
    await press("Spent this month");
    expect(found()).toEqual(["Alpha", "Gamma", "Beta", "Old"]);

    expect(callsTo(fetch, "/api/keys/search")).toHaveLength(1);
  });

  it("is kept when I come back to the page, and forgotten at log out", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [SPENT]: [answer(list([APPS[1]]))],
      "/api/providers": [answer({ providers: [] })],
      "/api/logout": [done],
      "/api/login": [answer(ADMIN)],
    });
    await open("/apps");
    await press("Spent this month");
    await followInMenu("Providers");

    await followInMenu("Apps");
    expect(sorted()).toEqual(["Spent this month descending"]);
    expect(names()).toEqual(["Report writer"]);

    await press("Log out");
    type("Username", "asha");
    type("Password", "correct horse");
    await press("Log in");
    await followInMenu("Apps");
    expect(sorted()).toEqual(["App ascending"]);
  });

  it("works on the Live map's other apps", async () => {
    const others = "others=true&measure=requests&timeframe=month";
    gateway({
      "/api/me": [answer(ADMIN)],
      [`/api/apps?${others}`]: [answer(list([APPS[0], APPS[1]], { of: 2 }))],
      [`/api/apps?${others}&sort=spent&order=desc`]: [answer(list([APPS[1], APPS[0]], { of: 2 }))],
    });
    await open(`/apps?${others}`);

    await press("Spent this month");

    expect(names()).toEqual(["Report writer", "Survey chat"]);
  });
});

describe("the Live map's other busy apps", () => {
  const MONTH = "/api/apps?others=true&measure=requests&timeframe=month";
  const WITHIN = "/api/apps/search?others=true&measure=requests&timeframe=month";
  const OTHERS = "/apps?others=true&measure=requests&timeframe=month";
  const some = (apps: object[], of = apps.length, changes = {}) => answer(list(apps, { of, ...changes }));
  const said = () => document.querySelector(".from-map p")?.textContent;
  const openLink = async (name: RegExp) => {
    fireEvent.click(screen.getByRole("link", { name }));
    await pass();
  };
  // The map with one app of its own and one other, whose line leads to the list.
  const map = answer({
    price_list: "real",
    tiles: { requests_per_minute: null, answered: null, reply_time: null, spent: { amount: "0.00", budget: "0.00" } },
    apps: [{ id: 1, name: "Survey chat", requests: 9, refused: 0, failed: 0 }],
    other_apps: [{ id: 2, requests: 1, refused: 0, failed: 0 }],
    gateway: { running: 0, requests: 10, refused: 0, unknown_key: 0 },
    providers: [],
  });
  const server = (replies: Record<string, Reply[]> = {}) =>
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      "/api/apps/2": [unreachable],
      "/api/live-map?measure=budget&timeframe=3-days": [map], // where the map opens
      "/api/live-map?measure=requests&timeframe=3-days": [map],
      "/api/apps?others=true&measure=requests&timeframe=3-days": [some([APPS[1]])],
      ...replies,
    });

  it("are the only ones listed, under a line that says so, with the way back to all", async () => {
    const fetch = server({ [MONTH]: [some([APPS[1], APPS[2]], 893)] });
    await open(OTHERS);

    expect(said()).toBe("893 other busy apps from the Live map, last 30 days");
    expect(names()).toEqual(["Report writer", "Summariser"]);
    expect(callsTo(fetch, "/api/apps")).toHaveLength(0);

    await press("Show all apps");

    expect(window.location.pathname + window.location.search).toBe("/apps");
    expect(names()).toHaveLength(5);
    expect(said()).toBeUndefined();
  });

  it.each([
    ["measure=budget", "2 other apps with a budget from the Live map"],
    ["", "2 other apps with a budget from the Live map"],
    ["measure=height", "2 other apps with a budget from the Live map"],
    ["measure=spent", "2 other apps with spending from the Live map, last 30 days"],
  ])("say what the map's bands showed: %s", async (query, line) => {
    const measure = query === "measure=spent" ? "spent" : "budget";
    server({ [`/api/apps?others=true&measure=${measure}&timeframe=month`]: [some([APPS[1], APPS[2]])] });

    await open(`/apps?others=true&timeframe=month&${query}`);

    expect(said()).toBe(line);
    expect(names()).toEqual(["Report writer", "Summariser"]);
  });

  it.each([
    ["budget", "2 other apps with a budget at OpenAI from the Live map"],
    ["requests", "2 other busy apps at OpenAI from the Live map, last 30 days"],
  ])("say which provider's map of %s they're from", async (measure, line) => {
    const query = `others=true&measure=${measure}&timeframe=month&provider=openai`;
    server({ [`/api/apps?${query}`]: [some([APPS[1], APPS[2]])] });

    await open(`/apps?${query}`);

    expect(said()).toBe(line);
  });

  it("are of all providers for a name that's none of them", async () => {
    server({ [MONTH]: [some([APPS[1]])] });

    await open(`${OTHERS}&provider=mistral`);

    expect(said()).toBe("1 other busy app from the Live map, last 30 days");
  });

  it.each([
    ["budget", "", "No other apps with a budget any more"],
    ["spent", "", "No other apps with spending in this period any more"],
    ["spent", "&provider=openai", "No other apps with spending at OpenAI in this period any more"],
  ])("say when none are left on a map of %s%s", async (measure, provider, none) => {
    const query = `others=true&measure=${measure}&timeframe=month${provider}`;
    server({ [`/api/apps?${query}`]: [some([])] });

    await open(`/apps?${query}`);

    expect(screen.getByRole("cell", { name: none })).toBeInTheDocument();
  });

  it("are named by a custom timeframe's dates", async () => {
    const query = "others=true&measure=requests&timeframe=custom&from=2026-12-14&to=2026-12-20&also=7";
    server({ [`/api/apps?${query}`]: [some([APPS[1]])] });

    await open(`/apps?${query}`);

    expect(said()).toBe("1 other busy app from the Live map, 14 Dec 2026 to 20 Dec 2026");
  });

  it("load 50 more at a time, of the same map", async () => {
    server({
      [MONTH]: [some(many(1, 50), 52, { more: true })],
      [`${MONTH}&after=50`]: [some(many(51, 52), 52)],
    });
    await open(OTHERS);

    await press("Load more");

    expect(names()).toHaveLength(52);
  });

  it("are searched with a box of their own, and the plain page keeps what was searched on it", async () => {
    const fetch = server({
      [NAMES]: [answer(list([APPS[0]]))],
      "/api/apps/search?others=true&measure=requests&timeframe=3-days": [some([APPS[2]], 1)],
    });
    await open("/apps");
    type("Search apps", "surv");
    await pass(500);
    await followInMenu("Live map");
    fireEvent.click(screen.getByRole("radio", { name: "Requests" }));
    await pass();
    await openLink(/^1 other busy app/);
    expect(box()).toHaveValue("");

    type("Search apps", "summ");
    await pass(500);
    expect(names()).toEqual(["Summariser"]);
    expect(bodies(fetch, "/api/apps/search?others=true&measure=requests&timeframe=3-days")).toEqual(['{"search":"summ"}']);
    expect(window.location.href).not.toContain("summ");

    await followInMenu("Apps");

    expect(window.location.search).toBe("");
    expect(box()).toHaveValue("surv");
    expect(names()).toEqual(["Survey chat"]);
    await followInMenu("Live map");
    await openLink(/^1 other busy app/);
    expect(box()).toHaveValue("");
  });

  it("are the same list again, with what was searched in it, on Back from an app's page", async () => {
    server({ [MONTH]: [some([APPS[1]])], [WITHIN]: [some([APPS[1]])] });
    await open(OTHERS);
    type("Search apps", "writer");
    await pass(500);
    await openLink(/Report writer/);
    expect(window.location.pathname).toBe("/apps/2");

    act(() => window.history.back());
    await pass(100);

    expect(window.location.pathname + window.location.search).toBe(OTHERS);
    expect(box()).toHaveValue("writer");
    expect(names()).toEqual(["Report writer"]);
  });

  it("are searched without the keys, whose apps may be others, and say nothing of Enter", async () => {
    const fetch = server({ [MONTH]: [some([APPS[1]])], [WITHIN]: [some([], 1)] });
    await open(OTHERS);
    expect(box()).toHaveAttribute("placeholder", "Name, developer, or Status:unused");
    type("Search apps", "8f3k");

    fireEvent.submit(box());
    await pass();

    expect(callsTo(fetch, "/api/keys/search")).toHaveLength(0);
    expect(screen.getByRole("cell", { name: "No apps match" })).toBeInTheDocument();
  });

  it.each(["-5", "1.5", "2147483648", "x"])("are listed without an added app that can't be one: %s", async (also) => {
    server({ [MONTH]: [some([APPS[1]])] });

    await open(`${OTHERS}&also=${also}`);

    expect(names()).toEqual(["Report writer"]);
  });

  it("say when none are left, and not that there are no apps", async () => {
    server({ [MONTH]: [some([])] });

    await open(OTHERS);

    expect(screen.getByRole("cell", { name: "No other busy apps in this period any more" })).toBeInTheDocument();
    expect(said()).toBe("0 other busy apps from the Live map, last 30 days");
    expect(heading("No apps yet")).not.toBeInTheDocument();
  });
});

describe("the key search", () => {
  const SEARCH = "/api/keys/search";
  // What the gateway answers: one match per key, and the rows of those apps.
  const matches = (...found: [appId: number, cancelled: boolean][]) =>
    answer({
      matches: found.map(([app_id, cancelled]) => ({ app_id, cancelled })),
      apps: APPS.filter((listed) => found.some(([appId]) => appId === listed.id)),
    });
  // No name or developer holds the text, as with a part of a key.
  const keysOnly = (...replies: Reply[]) =>
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [answer(list([]))],
      [SEARCH]: replies,
    });
  const enter = async () => {
    fireEvent.submit(box());
    await pass();
  };
  const marks = () => rows().map((row) => [...row.querySelectorAll("b .pill")].map((mark) => mark.textContent));
  const appNames = () => rows().map((row) => row.querySelector("b > span")?.textContent);
  const sent = (fetch: ReturnType<typeof gateway>) => bodies(fetch, SEARCH);

  it("is never asked for by typing alone", async () => {
    const fetch = keysOnly(matches([1, false]));
    await open("/apps");

    type("Search apps", "8f3k");
    await pass(5000);

    expect(sent(fetch)).toEqual([]);
    expect(callsTo(fetch, NAMES)).toHaveLength(1);
  });

  it("shows on Enter the apps whose key matches, then the ones found by name, each once", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      // Report writer and Old pilot hold the text in their name too.
      [NAMES]: [answer(list([APPS[1], APPS[4]]))],
      [SEARCH]: [matches([1, true], [1, false], [5, true])],
    });
    await open("/apps");
    type("Search apps", "rite");
    expect(sent(fetch)).toEqual([]);

    await enter();

    expect(sent(fetch)).toEqual(['{"part":"rite"}']);
    expect(bodies(fetch, NAMES)).toEqual(['{"search":"rite"}']);
    expect(appNames()).toEqual(["Survey chat", "Old pilot", "Report writer"]);
    expect(marks()).toEqual([["Key match", "Key match, cancelled"], ["Key match, cancelled"], []]);
    expect(window.location.href).not.toContain("rite");
  });

  it("finds the app of a key that isn't loaded yet", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [answer(list([]))],
      [SEARCH]: [answer({ matches: [{ app_id: 999, cancelled: false }], apps: [app(999, "Far down")] })],
    });
    await open("/apps");
    type("Search apps", "8f3k");

    await enter();

    expect(appNames()).toEqual(["Far down"]);
    expect(noMatch()).not.toBeInTheDocument();
  });

  it("doesn't put the rows of an older search behind the key's apps while the names are still asked", async () => {
    const byName = held();
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [byName.reply],
      [SEARCH]: [matches([4, false])],
    });
    await open("/apps");
    type("Search apps", "8f3k");

    await enter();
    expect(appNames()).toEqual(["Locked away"]);
    await byName.release(answer(list([APPS[0]])));

    expect(appNames()).toEqual(["Locked away", "Survey chat"]);
  });

  it("keeps the key's apps on top through Load more", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [
        answer(list(many(101, 150), { more: true })),
        answer(list([...many(151, 151), APPS[0]])),
      ],
      [SEARCH]: [matches([1, false])],
    });
    await open("/apps");
    type("Search apps", "app");
    await enter();

    await press("Load more");

    expect(appNames()).toEqual(["Survey chat", ...many(101, 151).map((row) => row.name)]);
  });

  it("drops the key matches when the text changes", async () => {
    keysOnly(matches([1, false]));
    await open("/apps");
    type("Search apps", "8f3k");
    await enter();
    expect(appNames()).toEqual(["Survey chat"]);

    type("Search apps", "8f3");

    expect(noMatch()).toBeInTheDocument();
  });

  it.each([
    ["answer", matches([1, false])],
    ["refusal", refused(400, "bad_request", "too short")],
  ])("ignores a late %s for an older text", async (_, late) => {
    const search = held();
    keysOnly(search.reply);
    await open("/apps");
    type("Search apps", "8f3k");
    await enter();
    type("Search apps", "8f3kx");

    await search.release(late);

    expect(noMatch()).toBeInTheDocument();
    expect(screen.queryByText("too short")).not.toBeInTheDocument();
  });

  it("drops a late refusal for a text that was changed, changed back and searched again", async () => {
    const [first, second] = [held(), held()];
    keysOnly(first.reply, second.reply);
    await open("/apps");
    type("Search apps", "8f3k");
    await enter();
    type("Search apps", "8f3");
    type("Search apps", "8f3k");
    await enter();

    await first.release(refused(400, "bad_request", "too short"));
    await second.release(matches([1, false]));

    expect(appNames()).toEqual(["Survey chat"]);
    expect(screen.queryByText("too short")).not.toBeInTheDocument();
  });

  it("searches once when Enter is pressed twice", async () => {
    const fetch = keysOnly(matches([1, false]));
    await open("/apps");
    type("Search apps", "8f3k");

    await enter();
    await enter();

    expect(sent(fetch)).toHaveLength(1);
  });

  it("says a refusal, and Enter tries again", async () => {
    const fetch = keysOnly(refused(400, "bad_request", "Type at least 3 characters"));
    await open("/apps");
    type("Search apps", "8f");

    await enter();
    expect(screen.getByText("Type at least 3 characters")).toBeInTheDocument();
    await enter();

    expect(sent(fetch)).toHaveLength(2);
  });

  it.each([
    { me: VIEWER, typed: "8f3k" },
    { me: ADMIN, typed: " " },
  ])("sends nothing for $me.role who typed '$typed'", async ({ me, typed }) => {
    const fetch = gateway({ "/api/me": [answer(me)], "/api/apps": [answer(LIST)], [NAMES]: [answer(list([]))] });
    await open("/apps");
    type("Search apps", typed);

    await enter();

    expect(sent(fetch)).toEqual([]);
  });

  it.each(["key:8f3k", " KEY: 8f3k ", 'key:"8f3k"', 'key: "8f3k'])("takes '%s' for the key part 8f3k", async (typed) => {
    const fetch = keysOnly(matches([1, false]));
    await open("/apps");
    type("Search apps", typed);

    await enter();

    expect(sent(fetch)).toEqual(['{"part":"8f3k"}']);
    expect(appNames()).toEqual(["Survey chat"]);
    expect(window.location.href).not.toContain("8f3k");
  });

  it("asks nothing for key: with nothing behind it", async () => {
    const fetch = keysOnly();
    await open("/apps");
    type("Search apps", "key: ");

    await enter();

    expect(sent(fetch)).toEqual([]);
  });

  it("tells an admin to press Enter, until the keys were asked", async () => {
    const search = held();
    keysOnly(search.reply);
    await open("/apps");
    type("Search apps", "8f3k");
    await pass(500);
    expect(noMatch()).toHaveTextContent(HINT);

    await enter();
    expect(noMatch()).toHaveTextContent(/^No apps match$/);
    await search.release(matches());

    expect(noMatch()).toHaveTextContent(/^No apps match$/);
    type("Search apps", "8f3kx");
    expect(noMatch()).toHaveTextContent(HINT);
  });

  it("tells to press Enter again after a refusal", async () => {
    keysOnly(refused(400, "bad_request", "too short"));
    await open("/apps");
    type("Search apps", "8f");

    await enter();

    expect(noMatch()).toHaveTextContent(HINT);
  });

  it("never tells a viewer to press Enter", async () => {
    gateway({ "/api/me": [answer(VIEWER)], "/api/apps": [answer(LIST)], [NAMES]: [answer(list([]))] });
    await open("/apps");
    type("Search apps", "8f3k");
    await enter();

    expect(noMatch()).toHaveTextContent(/^No apps match$/);
  });

  it("asks the browser to keep and check nothing that's typed", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)] });

    await open("/apps");

    expect(box()).toHaveAttribute("autocomplete", "off");
    expect(box()).toHaveAttribute("spellcheck", "false");
  });
});
