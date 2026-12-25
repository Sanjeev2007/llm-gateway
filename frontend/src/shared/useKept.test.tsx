// Task 145: a search stays until it's cleared, and a timeframe until another is picked, inside the whole app with a
// stand-in gateway.
import { act, fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  addDeveloper,
  cancelKey,
  changeDeveloperEmail,
  createKey,
  deleteApp,
  removeDeveloper,
  renameApp,
  setBudgets,
} from "../api";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  done,
  fakeTimersForEachTest,
  gateway,
  held,
  loggedOut,
  open,
  pass,
  pickFrom,
  press,
  refused,
  search,
  type,
  typeDate,
  type Reply,
  follow,
  followInMenu,
  USAGE_TOTAL,
} from "../test-gateway";

const request = (id: string) => ({
  request_id: id,
  app: { name: "Survey chat", deleted: false },
  status: "done",
  reason: null,
  backup: false,
  tokens_in: 1,
  tokens_out: 1,
  real_cost: "0.01",
  demo_cost: null,
  took_ms: 100,
  sent_at: "2026-12-25T10:00:00Z",
});
const requests = (...ids: string[]) => answer({ price_list: "real", more: false, requests: ids.map(request) });

const app = (id: number, name: string) => ({
  id,
  name,
  status: "active",
  key_start: "gw_8f3k…",
  key_state: "working",
  developers: 1,
  found_by_developers: [],
  requests_7d: 0,
  spent: "0.00",
  last_used: null,
});
const apps = (...names: string[]) =>
  answer({ price_list: "real", more: false, apps: names.map((name, i) => app(i + 1, name)) });
const KEY_FOUND = answer({ matches: [{ app_id: 9, cancelled: false }], apps: [app(9, "Key owner")] });

const people = (username: string) => {
  const person = { username, email: `${username}@example.com`, role: "viewer", status: "approved" };
  const none = { people: [], total: 0, more: false };
  return answer({ everyone: { waiting: 0, people: 1, blocked: 0 }, waiting: none, people: { people: [person], total: 1, more: false }, blocked: none });
};

const record = {
  id: 1,
  when: "2026-12-20T14:30:00Z",
  who: "asha",
  kind: "Person",
  what: "Removed sam",
  from: null,
  to: null,
};

function dashboardWith(replies: Record<string, Reply[]> = {}) {
  return gateway({
    "/api/me": [answer(ADMIN)],
    "/api/requests": [requests("all-1", "all-2")],
    "/api/requests?search=3": [requests("found-3")],
    "/api/requests/found-3": [refused(404, "not_found", "not found")],
    "/api/apps": [apps("Survey chat", "Report writer")],
    "/api/apps/search": [apps()],
    "/api/keys/search": [KEY_FOUND],
    "/api/people": [people("asha")],
    "/api/people?search=vic": [people("vic")],
    "/api/audit/filters": [answer({ who: ["asha", "tom"], kinds: ["Person"], gateway: false })],
    "/api/audit?timeframe=week": [answer({ records: [record], total: 1, more: false })],
    "/api/audit?who=tom&kind=Person&search=sam&timeframe=week": [answer({ records: [record], total: 1, more: false })],
    "/api/audit?who=tom&timeframe=week": [answer({ records: [record], total: 1, more: false })],
    "/api/audit?who=tom&kind=Person&timeframe=week": [answer({ records: [record], total: 1, more: false })],
    "/api/logout": [done],
    "/api/login": [answer(ADMIN)],
    ...replies,
  });
}

// The empty Apps list, to an admin whose keys weren't asked for.
const ASK_WITH_ENTER = "No apps match. Press Enter to search the keys.";

const box = (label: string) => screen.getByRole("textbox", { name: label });
const names = () => screen.getAllByRole("row").slice(1).map((row) => row.querySelector("b > span")?.textContent);
const rowText = () => screen.getAllByRole("row").slice(1).map((row) => row.textContent).join(" ");

async function enter(label: string) {
  fireEvent.submit(box(label));
  await pass();
}

// The menu's link: the top line can have one of the same name.
async function goBack() {
  act(() => window.history.back());
  await pass(100);
}

async function logInAgain() {
  type("Username", "asha");
  type("Password", "test-password");
  await press("Log in");
}

fakeTimersForEachTest();

// Opens Apps and searches the whole list for a part of a key, which only Enter asks for.
async function findKey() {
  await open("/apps");
  await search("Search apps", "PART8f3k");
  await enter("Search apps");
}

describe("a search that stays", () => {
  it.each([
    ["the menu", () => followInMenu("Requests")],
    ["Back", goBack],
  ])("is still there on Requests after a request was opened, coming back by %s", async (_, comeBack) => {
    const fetch = dashboardWith();
    await open("/requests");
    await search("Search requests", "3");
    fireEvent.click(screen.getByRole("link", { name: /found-3/ }));
    await pass();
    expect(window.location.pathname).toBe("/requests/found-3");

    await comeBack();

    expect(box("Search requests")).toHaveValue("3");
    expect(rowText()).toContain("found-3");
    // Asked again for fresh results, and never for the full list first.
    expect(callsTo(fetch, "/api/requests?search=3")).toHaveLength(2);
    expect(callsTo(fetch, "/api/requests")).toHaveLength(1);
  });

  it("is gone once the box is emptied, also after coming back to it", async () => {
    dashboardWith();
    await open("/requests");
    await search("Search requests", "3");
    await followInMenu("Apps");
    await followInMenu("Requests");

    type("Search requests", "");
    await pass();
    expect(rowText()).toContain("all-1");
    await followInMenu("Apps");
    await followInMenu("Requests");

    expect(box("Search requests")).toHaveValue("");
    expect(rowText()).toContain("all-1");
  });

  it("is the last one searched when more was typed and the page left at once", async () => {
    dashboardWith();
    await open("/requests");
    await search("Search requests", "3");
    type("Search requests", "34");

    await followInMenu("Apps");
    await followInMenu("Requests");

    expect(box("Search requests")).toHaveValue("3");
    expect(rowText()).toContain("found-3");
  });

  it("is kept on People", async () => {
    dashboardWith();
    await open("/people");
    await search("Search people", "vic");

    await followInMenu("Apps");
    await followInMenu("People");

    expect(box("Search people")).toHaveValue("vic");
    expect(screen.getByRole("link", { name: /vic/ })).toBeInTheDocument();
  });

  it("is kept on Audit, with Who and Kind of change", async () => {
    const fetch = dashboardWith();
    await open("/audit");
    await pickFrom("Who", "tom");
    await pickFrom("Kind of change", "Person");
    await search("Search the audit", "sam");

    await followInMenu("Apps");
    await followInMenu("Audit");

    expect(box("Search the audit")).toHaveValue("sam");
    expect(screen.getByRole("combobox", { name: "Who" })).toHaveTextContent("tom");
    expect(screen.getByRole("combobox", { name: "Kind of change" })).toHaveTextContent("Person");
    expect(callsTo(fetch, "/api/audit?who=tom&kind=Person&search=sam&timeframe=week")).toHaveLength(2);
    expect(callsTo(fetch, "/api/audit?timeframe=week")).toHaveLength(1);
  });

  it("keeps what a key search found on Apps, and doesn't ask for it again", async () => {
    const fetch = dashboardWith();
    await findKey();

    await followInMenu("Requests");
    await followInMenu("Apps");
    expect(box("Search apps")).toHaveValue("PART8f3k");
    expect(names()).toEqual(["Key owner"]);
    await enter("Search apps");

    expect(callsTo(fetch, "/api/keys/search")).toHaveLength(1);
    // The names are asked again, the full list only the first time.
    expect(callsTo(fetch, "/api/apps/search")).toHaveLength(2);
    expect(callsTo(fetch, "/api/apps")).toHaveLength(1);
  });

  it("puts what's typed on Apps in no address and in none of the browser's storage", async () => {
    const fetch = dashboardWith();
    await findKey();

    await followInMenu("Requests");
    await followInMenu("Apps");

    expect(window.location.href).not.toContain("PART8f3k");
    expect(fetch.mock.calls.filter(([path]) => String(path).includes("PART8f3k"))).toEqual([]);
    expect(JSON.stringify([{ ...localStorage }, { ...sessionStorage }])).not.toContain("PART8f3k");
  });

  it("shows a key's app as the list has just loaded it", async () => {
    const renamed = { ...app(9, "Renamed owner"), status: "unused" };
    dashboardWith({
      "/api/apps/search": [apps(), answer({ price_list: "real", more: false, apps: [renamed] })],
    });
    await findKey();

    await followInMenu("Requests");
    await followInMenu("Apps");

    expect(names()).toEqual(["Renamed owner"]);
    expect(rowText()).toContain("Unused 3 months");
    expect(rowText()).toContain("Key match");
  });

  const developer = { developers: [] };
  it.each([
    ["a rename", "/api/apps/9/rename", () => renameApp(9, "New name")],
    ["a delete", "/api/apps/9/delete", () => deleteApp(9)],
    ["a new key", "/api/apps/9/key/create", () => createKey(9)],
    ["a cancelled key", "/api/apps/9/key/cancel", () => cancelKey(9, 1)],
    ["new budgets", "/api/apps/9/budgets", () => setBudgets(9, [])],
    ["an added developer", "/api/apps/9/developers", () => addDeveloper(9, "Sam", "sam@example.com")],
    ["a removed developer", "/api/apps/9/developers/2/remove", () => removeDeveloper(9, 2, 1)],
    ["a developer's new email", "/api/developers/2/email", () => changeDeveloperEmail(2, "sam@example.com")],
  ])("drops what a key search found after %s, and asks again only on Enter", async (_, path, change) => {
    const fetch = dashboardWith({ [path]: [answer(developer)] });
    await findKey();
    await followInMenu("Requests");

    await act(async () => void (await change()));
    await followInMenu("Apps");

    expect(box("Search apps")).toHaveValue("PART8f3k");
    expect(screen.getByRole("cell", { name: ASK_WITH_ENTER })).toBeInTheDocument();
    expect(callsTo(fetch, "/api/keys/search")).toHaveLength(1);
    await enter("Search apps");
    expect(callsTo(fetch, "/api/keys/search")).toHaveLength(2);
    expect(names()).toEqual(["Key owner"]);
  });

  it("keeps what a key search found when a change to an app was refused", async () => {
    dashboardWith({ "/api/apps/9/rename": [refused(409, "already_taken", "already taken")] });
    await findKey();
    await followInMenu("Requests");

    await act(async () => void (await renameApp(9, "Survey chat").catch(() => {})));
    await followInMenu("Apps");

    expect(names()).toEqual(["Key owner"]);
  });

  it("forgets the key matches when the text changes after coming back", async () => {
    dashboardWith();
    await findKey();
    await followInMenu("Requests");
    await followInMenu("Apps");

    await search("Search apps", "PART8f3");
    await followInMenu("Requests");
    await followInMenu("Apps");

    expect(screen.getByRole("cell", { name: ASK_WITH_ENTER })).toBeInTheDocument();
  });

  it("drops a key search answered after the page was left, so that Enter asks again", async () => {
    const late = held();
    const fetch = dashboardWith({ "/api/keys/search": [late.reply, KEY_FOUND] });
    await findKey();

    await followInMenu("Requests");
    await late.release(KEY_FOUND);
    await followInMenu("Apps");
    expect(screen.getByRole("cell", { name: ASK_WITH_ENTER })).toBeInTheDocument();
    await enter("Search apps");

    expect(callsTo(fetch, "/api/keys/search")).toHaveLength(2);
    expect(names()).toEqual(["Key owner"]);
  });

  it("shows no key match to an admin who is a viewer by then", async () => {
    dashboardWith({ "/api/me": [answer(ADMIN), answer(ADMIN), answer(VIEWER)] });
    await findKey();

    await followInMenu("Requests");
    await followInMenu("Apps");

    expect(screen.getByRole("cell", { name: "No apps match" })).toBeInTheDocument();
  });
});

describe("a kept search is forgotten", () => {
  async function searchEverywhere() {
    await open("/requests");
    await search("Search requests", "3");
    await followInMenu("Apps");
    await search("Search apps", "PART8f3k");
    await enter("Search apps");
    await followInMenu("People");
    await search("Search people", "vic");
    await followInMenu("Audit");
    await pickFrom("Who", "tom");
  }

  async function expectEveryBoxEmpty() {
    for (const [page, label] of [
      ["Requests", "Search requests"],
      ["Apps", "Search apps"],
      ["People", "Search people"],
      ["Audit", "Search the audit"],
    ]) {
      await followInMenu(page);
      expect(box(label)).toHaveValue("");
    }
    expect(screen.getByRole("combobox", { name: "Who" })).toHaveTextContent("Anyone");
    await followInMenu("Apps");
    expect(names()).toEqual(["Survey chat", "Report writer"]);
  }

  it("at a log out", async () => {
    dashboardWith();
    await searchEverywhere();

    await press("Log out");
    await logInAgain();

    await expectEveryBoxEmpty();
  });

  it("when the gateway ends the login", async () => {
    dashboardWith({ "/api/me": [answer(ADMIN), answer(ADMIN), answer(ADMIN), answer(ADMIN), loggedOut, answer(ADMIN)] });
    await searchEverywhere();

    await followInMenu("Requests");
    await logInAgain();

    await expectEveryBoxEmpty();
  });

  it("when someone else turns out to be logged in, as after a login in another tab", async () => {
    dashboardWith({ "/api/me": [answer(ADMIN), answer({ ...ADMIN, username: "mia" })] });
    await open("/requests");
    await search("Search requests", "3");

    await followInMenu("Apps");
    await followInMenu("Requests");

    expect(box("Search requests")).toHaveValue("");
    expect(rowText()).toContain("all-1");
  });
});

// An app's page, the two usage reports and a map with one app, each the same for every timeframe asked.
const appPage = (id: number) =>
  answer({
    id,
    name: `App ${id}`,
    deleted: false,
    last_used: null,
    price_list: "real",
    key: null,
    cancelled_keys: [],
    developers: [],
    budgets: [],
    limits: { requests_per_minute: 60, tokens_per_minute: 60000, max_running: 5 },
  });
const report = answer({
  price_list: "real",
  step: "day",
  total: USAGE_TOTAL,
  series: [{ ...USAGE_TOTAL, starts_at: "2026-12-20T00:00:00Z" }],
  models: [],
  reasons: [],
  apps: [{ ...USAGE_TOTAL, app: { id: 1, name: "App 1", deleted: false }, last_request: "2026-12-20T09:10:00Z" }],
});
const map = answer({
  price_list: "real",
  tiles: { requests_per_minute: null, answered: null, reply_time: null, spent: { amount: "0.00", budget: "0.00" } },
  apps: [{ id: 1, name: "Survey chat", requests: 1, refused: 0, failed: 0, amount: "0.00" }],
  other_apps: [],
  gateway: { running: 0, requests: 1, refused: 0, unknown_key: 0, amount: "0.00" },
  providers: [],
});
const records = answer({ records: [record], total: 1, more: false });

const MAP = "/api/live-map?measure=budget&";

// Whatever timeframe is asked: the addresses are built from the same words the page sends.
function timeframesWith(replies: Record<string, Reply[]> = {}) {
  const each = (path: string, reply: Reply, queries = ["month", "week", "day", "3-days", "hour"]) =>
    Object.fromEntries(queries.map((timeframe) => [`${path}timeframe=${timeframe}`, [reply]]));
  return dashboardWith({
    ...each(MAP, map),
    ...each("/api/usage?", report),
    ...each("/api/audit?", records),
    ...each("/api/apps/1/usage?", report),
    ...each("/api/apps/2/usage?", report),
    "/api/apps/1": [appPage(1)],
    "/api/apps/2": [appPage(2)],
    "/api/apps": [apps("App 1", "App 2")],
    ...replies,
  });
}

const picker = () => screen.getByRole("combobox", { name: "Timeframe" });
const address = () => window.location.search;

async function openApp(name: string) {
  await followInMenu("Apps");
  fireEvent.click(screen.getByRole("link", { name: new RegExp(name) }));
  await pass();
}

describe("a timeframe that stays", () => {
  it.each([
    ["Live map", "/", MAP, "3-days"],
    ["Usage", "/usage", "/api/usage?", "month"],
    ["Audit", "/audit", "/api/audit?", "week"],
  ])("is kept on %s, in the address again, with nothing loaded twice", async (name, path, api, fallback) => {
    const fetch = timeframesWith();
    await open(path);
    await pickFrom("Timeframe", "1 day");
    await followInMenu("Apps");
    const entries = window.history.length;

    await followInMenu(name);

    expect(picker()).toHaveTextContent("1 day");
    expect(address()).toBe("?timeframe=day");
    expect(window.history.length).toBe(entries + 1); // the menu's click, and no step of its own
    expect(callsTo(fetch, `${api}timeframe=day`)).toHaveLength(2);
    expect(callsTo(fetch, `${api}timeframe=${fallback}`)).toHaveLength(1); // the first opening only
  });

  it("is kept also when the menu is clicked on the page itself", async () => {
    timeframesWith();
    await open("/");
    await pickFrom("Timeframe", "1 week");

    await followInMenu("Live map");

    expect(picker()).toHaveTextContent("1 week");
    expect(address()).toBe("?timeframe=week");
  });

  it("is one for all apps' pages, and another one on Usage", async () => {
    const fetch = timeframesWith();
    await open("/apps/1");
    await pickFrom("Timeframe", "1 week");

    await followInMenu("Usage");
    expect(picker()).toHaveTextContent("1 month");
    await openApp("App 2");

    expect(picker()).toHaveTextContent("1 week");
    expect(callsTo(fetch, "/api/apps/2/usage?timeframe=week")).toHaveLength(1);
    expect(callsTo(fetch, "/api/apps/2/usage?timeframe=month")).toHaveLength(0);
  });

  it("gives way to the one in a link's address, which isn't remembered", async () => {
    timeframesWith();
    await open("/apps/1");
    await pickFrom("Timeframe", "1 week");
    await followInMenu("Usage");

    await follow("App 1"); // the "By app" row, on Usage's 30 days
    expect(picker()).toHaveTextContent("1 month");
    await openApp("App 1");

    expect(picker()).toHaveTextContent("1 week");
  });

  it("keeps a custom one with its dates", async () => {
    const custom = "/api/audit?timeframe=custom&from=2026-12-01&to=2026-12-05";
    timeframesWith({ [custom]: [records] });
    await open("/audit");
    await pickFrom("Timeframe", "Custom");
    await typeDate("From date", "01/12/2026");
    await typeDate("To date", "05/12/2026");

    await followInMenu("Apps");
    await followInMenu("Audit");

    expect(screen.getByRole("textbox", { name: "From date" })).toHaveValue("01/12/2026");
    expect(screen.getByRole("textbox", { name: "To date" })).toHaveValue("05/12/2026");
    expect(address()).toBe("?timeframe=custom&from=2026-12-01&to=2026-12-05");
  });

  it.each([
    ["Audit", "/audit?timeframe=custom&from=2026-12-01&to=2026-12-05"],
    ["Live map", "/?timeframe=week&also=1"],
  ])("is kept on %s after a reload, whose address has it", async (name, loaded) => {
    timeframesWith({ [`/api/audit${loaded.slice(6)}`]: [records], [`${MAP}${loaded.slice(2)}`]: [map] });
    await open(loaded);

    await followInMenu("Apps");
    await followInMenu(name);

    expect(window.location.pathname + address()).toBe(loaded);
  });

  it("keeps what's picked on a usage graph, each page its own", async () => {
    timeframesWith();
    await open("/usage");
    fireEvent.click(screen.getByRole("radio", { name: "Tokens" }));

    await followInMenu("Apps");
    await followInMenu("Usage");
    expect(screen.getByRole("radio", { name: "Tokens" })).toBeChecked();
    await openApp("App 1");

    expect(screen.getByRole("radio", { name: "Cost" })).toBeChecked();
  });

  it("keeps what the Live map's bands show, in the address again", async () => {
    timeframesWith({ "/api/live-map?measure=spent&timeframe=3-days": [map] });
    await open("/");
    fireEvent.click(screen.getByRole("radio", { name: "Spent" }));
    await pass();

    await followInMenu("Apps");
    await followInMenu("Live map");

    expect(screen.getByRole("radio", { name: "Spent" })).toBeChecked();
    expect(address()).toBe("?bands=spent");
  });

  it("keeps the Live map's provider, and an app opened from there leaves that app page's own pick alone", async () => {
    timeframesWith({
      [`${MAP}timeframe=3-days&provider=openai`]: [map],
      "/api/apps/1/usage?timeframe=month&provider=anthropic": [report],
      "/api/apps/1/usage?timeframe=3-days&provider=openai": [report],
    });
    const provider = () => screen.getByRole("combobox", { name: "Provider" });
    await open("/apps/1");
    await pickFrom("Provider", "Anthropic");
    await followInMenu("Live map");
    await follow("Survey chat: $0.00 a month");
    expect(provider()).toHaveTextContent("All providers");

    await followInMenu("Live map");
    await pickFrom("Provider", "OpenAI");
    await follow("Survey chat: $0.00 a month");
    expect(provider()).toHaveTextContent("OpenAI");

    await openApp("App 1");
    expect(provider()).toHaveTextContent("Anthropic");
    await followInMenu("Live map");
    expect(provider()).toHaveTextContent("OpenAI");
  });

  // The Live map on 1 week, with an app added by the search.
  async function addToMap() {
    const fetch = timeframesWith({
      [`${MAP}timeframe=week&also=1`]: [map],
      [`${MAP}timeframe=3-days&also=1`]: [map],
      "/api/apps/search": [apps("Survey chat")],
      [`${MAP}timeframe=day&also=1`]: [loggedOut], // only asked by the test of an ended login
    });
    await open("/");
    await pickFrom("Timeframe", "1 week");
    const search = screen.getByRole("combobox", { name: "Add an app to the map" });
    fireEvent.focus(search);
    fireEvent.change(search, { target: { value: "survey" } });
    await pass(500);
    fireEvent.click(screen.getByRole("option", { name: "Survey chat" }));
    await pass(500);
    return fetch;
  }
  const added = () => screen.getByRole("combobox", { name: "Add an app to the map" });

  it("comes back with the app that was added to the Live map", async () => {
    const fetch = await addToMap();
    await followInMenu("Usage");

    await followInMenu("Live map");

    expect(added()).toHaveValue("Survey chat");
    expect(picker()).toHaveTextContent("1 week");
    expect(address()).toBe("?timeframe=week&also=1");
    expect(callsTo(fetch, `${MAP}timeframe=week&also=1`)).toHaveLength(2);
    expect(callsTo(fetch, `${MAP}timeframe=week`)).toHaveLength(1);
  });

  it.each([
    ["a log out", () => press("Log out")],
    ["an ended login", () => pickFrom("Timeframe", "1 day")], // whose answer says so
  ])("is at its default again after %s", async (_, end) => {
    await addToMap();

    await end();
    await logInAgain();

    expect(picker()).toHaveTextContent("3 days");
    expect(added()).toHaveValue("");
    expect(address()).toBe("");
    await followInMenu("Usage");
    expect(picker()).toHaveTextContent("1 month");
  });
});
