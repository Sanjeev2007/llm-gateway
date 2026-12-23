import { fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ADMIN, VIEWER, answer, callsTo, gateway, heading, held, open, pass, press, refused, type, unreachable } from "../test-gateway";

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
const LIST = { price_list: "real", apps: APPS };

const rows = () => screen.getAllByRole("row").slice(1);
const texts = () => rows().map((row) => [...row.querySelectorAll("td")].map((cell) => cell.textContent));
const names = () => rows().map((row) => row.querySelector("b")?.textContent);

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
      ["SSurvey chatgw_8f3k…", "active", "2", "1,284", "$18.42", "2 min ago"],
      ["RReport writerkey cancelled", "unused 3 months", "2", "1,284", "$18.42", "2 min ago"],
      ["SSummariserno key yet", "active", "0", "0", "$18.42", "never"],
      ["LLocked away—", "active", "2", "1,284", "$18.42", "2 min ago"],
      ["OOld pilotkey cancelled", "deleted", "2", "1,284", "$18.42", "2 min ago"],
    ]);
    expect(rows()[4]).toHaveClass("deleted");
    expect(screen.getByRole("link", { name: /Survey chat/ })).toHaveAttribute("href", "/apps/1");
    expect(screen.queryByText("Demo prices")).not.toBeInTheDocument();
  });

  it("says Demo prices when that list is in use", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer({ ...LIST, price_list: "demo" })] });

    await open("/apps");

    expect(screen.getByText("Demo prices")).toBeInTheDocument();
  });

  it("narrows the list while part of a name is typed, and says when no app matches", async () => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)] });
    await open("/apps");
    const before = fetch.mock.calls.length;

    type("Search apps", "RI");
    expect(names()).toEqual(["Report writer", "Summariser"]);
    type("Search apps", "nothing like it");
    expect(screen.getByRole("cell", { name: "No apps match" })).toBeInTheDocument();
    type("Search apps", "");
    expect(names()).toHaveLength(5);
    expect(fetch.mock.calls.length).toBe(before);
  });

  it.each([
    [ADMIN, "Search apps by name, or any part of a key", 1],
    [VIEWER, "Search apps by name", 0],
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

    fireEvent.click(screen.getByText("unused 3 months"));
    await pass();

    expect(window.location.pathname).toBe("/apps/2");
  });

  it.each([
    [ADMIN, 2], // in the page's head, and in the empty box
    [VIEWER, 0],
  ])("says when there are no apps yet, to $role", async (me, buttons) => {
    gateway({ "/api/me": [answer(me)], "/api/apps": [answer({ price_list: "demo", apps: [] })] });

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

describe("the key search", () => {
  const SEARCH = "/api/keys/search";
  const matches = (...found: [appId: number, cancelled: boolean][]) =>
    answer({ matches: found.map(([app_id, cancelled]) => ({ app_id, cancelled })) });
  const enter = async () => {
    fireEvent.submit(screen.getByRole("textbox", { name: "Search apps" }));
    await pass();
  };
  const marks = () => rows().map((row) => [...row.querySelectorAll("b .pill")].map((mark) => mark.textContent));
  const appNames = () => rows().map((row) => row.querySelector("b > span")?.textContent);
  const sent = (fetch: ReturnType<typeof gateway>) => callsTo(fetch, SEARCH).map(([, init]) => init?.body);

  it("sends the text only on Enter, and marks the apps whose key matches among the name matches", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [SEARCH]: [matches([1, true], [1, false], [5, true])],
    });
    await open("/apps");

    type("Search apps", "rite");
    expect(appNames()).toEqual(["Report writer"]);
    expect(sent(fetch)).toEqual([]);
    await enter();

    expect(sent(fetch)).toEqual(['{"part":"rite"}']);
    expect(appNames()).toEqual(["Survey chat", "Report writer", "Old pilot"]);
    expect(marks()).toEqual([["key match", "key match, cancelled"], [], ["key match, cancelled"]]);
    expect(window.location.href).not.toContain("rite");
  });

  it("drops the key matches when the text changes", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)], [SEARCH]: [matches([1, false])] });
    await open("/apps");
    type("Search apps", "8f3k");
    await enter();
    expect(appNames()).toEqual(["Survey chat"]);

    type("Search apps", "8f3");

    expect(screen.getByRole("cell", { name: "No apps match" })).toBeInTheDocument();
  });

  it.each([
    ["answer", matches([1, false])],
    ["refusal", refused(400, "bad_request", "too short")],
  ])("ignores a late %s for an older text", async (_, late) => {
    const search = held();
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)], [SEARCH]: [search.reply] });
    await open("/apps");
    type("Search apps", "8f3k");
    await enter();
    type("Search apps", "8f3kx");

    await search.release(late);

    expect(screen.getByRole("cell", { name: "No apps match" })).toBeInTheDocument();
    expect(screen.queryByText("too short")).not.toBeInTheDocument();
  });

  it("drops a late refusal for a text that was changed, changed back and searched again", async () => {
    const [first, second] = [held(), held()];
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)], [SEARCH]: [first.reply, second.reply] });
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
    const fetch = gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)], [SEARCH]: [matches([1, false])] });
    await open("/apps");
    type("Search apps", "8f3k");

    await enter();
    await enter();

    expect(sent(fetch)).toHaveLength(1);
  });

  it("says a refusal, and Enter tries again", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST)],
      [SEARCH]: [refused(400, "bad_request", "Type at least 3 characters")],
    });
    await open("/apps");
    type("Search apps", "8f");

    await enter();
    expect(screen.getByText("Type at least 3 characters")).toBeInTheDocument();
    await enter();

    expect(sent(fetch)).toHaveLength(2);
  });

  it("loads the list again when the key is of an app that isn't on it yet", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST), answer({ ...LIST, apps: [...APPS, app(6, "Just added")] })],
      [SEARCH]: [matches([6, false])],
    });
    await open("/apps");
    type("Search apps", "8f3k");

    await enter();

    expect(appNames()).toEqual(["Just added"]);
  });

  it("keeps the list, the text and the matches when loading the list again fails", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer(LIST), unreachable],
      // One app that's on the list, and one that was added since.
      [SEARCH]: [matches([1, false], [6, false])],
    });
    await open("/apps");
    type("Search apps", "8f3k");

    await enter();
    await enter();

    expect(screen.getByText("Couldn't load the page again. What you see may be out of date.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Search apps" })).toHaveValue("8f3k");
    expect(appNames()).toEqual(["Survey chat"]);
    expect(marks()).toEqual([["key match"]]);
    expect(callsTo(fetch, "/api/apps")).toHaveLength(2);
    expect(sent(fetch)).toHaveLength(1);
  });

  it.each([
    { me: VIEWER, typed: "8f3k" },
    { me: ADMIN, typed: " " },
  ])("sends nothing for $me.role who typed '$typed'", async ({ me, typed }) => {
    const fetch = gateway({ "/api/me": [answer(me)], "/api/apps": [answer(LIST)] });
    await open("/apps");
    type("Search apps", typed);

    await enter();

    expect(sent(fetch)).toEqual([]);
  });

  it("asks the browser to keep and check nothing that's typed", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)] });

    await open("/apps");

    const box = screen.getByRole("textbox", { name: "Search apps" });
    expect(box).toHaveAttribute("autocomplete", "off");
    expect(box).toHaveAttribute("spellcheck", "false");
  });
});
