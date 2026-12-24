import { fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ADMIN, VIEWER, answer, callsTo, gateway, heading, held, open, pass, press, refused, type, unreachable, type Reply } from "../test-gateway";

const app = (id: number, name: string, changes = {}) => ({
  id,
  name,
  status: "active",
  key_start: "gw_8f3k…",
  key_state: "working",
  developers: 2,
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
const list = (apps: object[], changes = {}) => ({ price_list: "real", apps, total: apps.length, more: false, ...changes });
const LIST = list(APPS);
const NAMES = "/api/apps/search";
// "app 001" and on, with these ids.
const many = (first: number, last: number, changes = {}) =>
  Array.from({ length: last - first + 1 }, (_, i) => app(first + i, `app ${String(first + i).padStart(3, "0")}`, changes));

const rows = () => screen.getAllByRole("row").slice(1);
const texts = () => rows().map((row) => [...row.querySelectorAll("td")].map((cell) => cell.textContent));
const names = () => rows().map((row) => row.querySelector("b")?.textContent);
const box = () => screen.getByRole("textbox", { name: "Search apps" });
const count = () => screen.getByRole("heading", { level: 1 }).textContent!.trim();
const noMatch = () => screen.queryByRole("cell", { name: "No apps match" });
const bodies = (fetch: ReturnType<typeof gateway>, path: string) => callsTo(fetch, path).map(([, init]) => init?.body);

beforeEach(() => {
  vi.useFakeTimers({ now: new Date("2026-12-23T12:00:00Z") });
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("the Apps page", () => {
  it("shows every app with its key, status, developers, requests, spending and last use", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)] });

    await open("/apps");

    expect(screen.getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual([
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
    expect(rows()[4]).toHaveClass("faint");
    expect(screen.getByRole("link", { name: /Survey chat/ })).toHaveAttribute("href", "/apps/1");
    expect(screen.queryByText("Demo prices")).not.toBeInTheDocument();
    expect(count()).toBe("Apps 5 apps");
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
    expect(count()).toBe("Apps 2 apps");
    expect(window.location.href).not.toContain("ri");

    type("Search apps", "nothing like it");
    await pass(500);
    expect(noMatch()).toBeInTheDocument();
    expect(box()).toHaveValue("nothing like it");
    expect(count()).toBe("Apps 0 apps");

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
    [ADMIN, "App name, developer, or any part of a key", 1],
    [VIEWER, "App name or developer", 0],
  ])("lists the same apps for $role, with the search box and buttons that fit", async (me, placeholder, buttons) => {
    gateway({ "/api/me": [answer(me)], "/api/apps": [answer(LIST)] });

    await open("/apps");

    expect(names()).toEqual(APPS.map((listed) => listed.name));
    expect(screen.getByRole("textbox", { name: "Search apps" })).toHaveAttribute("placeholder", placeholder);
    expect(screen.queryAllByRole("button", { name: "New app" })).toHaveLength(buttons);
  });

  it("opens the app's page from its row", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)] });
    await open("/apps");

    fireEvent.click(screen.getByText("Unused 3 months"));
    await pass();

    expect(window.location.pathname).toBe("/apps/2");
  });

  it.each([
    [ADMIN, 2], // in the page's head, and in the empty box
    [VIEWER, 0],
  ])("says when there are no apps yet, to $role", async (me, buttons) => {
    gateway({ "/api/me": [answer(me)], "/api/apps": [answer(list([], { price_list: "demo" }))] });

    await open("/apps");

    expect(heading("No apps yet")).toBeInTheDocument();
    expect(screen.getByText("Add an app to give it a key, limits and a budget.")).toBeInTheDocument();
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

describe("Load more on the Apps page", () => {
  const first = list(many(1, 50), { total: 1060, more: true });

  it("adds the next 50 behind the ones shown, and counts them", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(first)],
      "/api/apps?after=50": [answer(list(many(51, 60), { total: 1060 }))],
    });
    await open("/apps");
    expect(count()).toBe("Apps 50 of 1,060 apps");

    await press("Load more");

    expect(names()).toEqual(many(1, 60).map((row) => row.name));
    expect(count()).toBe("Apps 60 of 1,060 apps");
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(callsTo(fetch, "/api/apps?after=50")).toHaveLength(1);
  });

  it("asks for more of a search with the text in the body", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [answer(first), answer(list(many(51, 52), { total: 52 }))],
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
      "/api/apps?after=50": [answer(list([app(2, "app 050 b"), app(51, "app 051")], { total: 51 }))],
    });
    await open("/apps");

    await press("Load more");

    expect(names()).toHaveLength(51);
    expect(names().slice(-2)).toEqual(["app 050 b", "app 051"]);
  });

  it("goes on from the app before when the last one shown was deleted meanwhile", async () => {
    const gone = app(90, "gone", { status: "deleted" });
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(first)],
      // Behind the deleted app 050, the gateway has only deleted ones.
      "/api/apps?after=50": [answer(list([gone], { total: 53 }))],
      "/api/apps?after=49": [answer(list([...many(51, 52), app(50, "app 050", { status: "deleted" }), gone], { total: 53 }))],
    });
    await open("/apps");

    await press("Load more");

    expect(names()).toEqual([...many(1, 49).map((row) => row.name), "app 051", "app 052", "app 050", "gone"]);
    expect(callsTo(fetch, "/api/apps?after=49")).toHaveLength(1);
  });

  it("doesn't ask twice when the last app shown was deleted already", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(list(many(1, 50, { status: "deleted" }), { total: 51, more: true }))],
      "/api/apps?after=50": [answer(list(many(51, 51, { status: "deleted" }), { total: 51 }))],
    });
    await open("/apps");

    await press("Load more");

    expect(names()).toHaveLength(51);
    expect(callsTo(fetch, "/api/apps?after=49")).toEqual([]);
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
    expect(count()).toBe("Apps 3 apps");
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

  it("keeps the key's apps on top through Load more, and counts once all are loaded", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [NAMES]: [
        answer(list(many(101, 150), { total: 52, more: true })),
        answer(list([...many(151, 151), APPS[0]], { total: 52 })),
      ],
      [SEARCH]: [matches([1, false])],
    });
    await open("/apps");
    type("Search apps", "app");
    await enter();
    expect(count()).toBe("Apps");

    await press("Load more");

    expect(appNames()).toEqual(["Survey chat", ...many(101, 151).map((row) => row.name)]);
    expect(count()).toBe("Apps 52 apps");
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

  it("asks the browser to keep and check nothing that's typed", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)] });

    await open("/apps");

    expect(box()).toHaveAttribute("autocomplete", "off");
    expect(box()).toHaveAttribute("spellcheck", "false");
  });
});
