// Tasks 65, 131 and 82: the Requests page, its search and status pick, inside the whole app with a stand-in gateway.
import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { RequestRow } from "../api";
import {
  ADMIN,
  answer,
  callsTo,
  columns,
  fakeTimersForEachTest,
  followInMenu,
  gateway,
  heading,
  held,
  open,
  pass,
  pickFrom,
  press,
  refused,
  search,
  rows,
  type Reply,
  follow,
} from "../test-gateway";

const NOW = new Date(2026, 11, 23, 15, 0, 0);
const EMPTY = "Every request an app sends, including refused ones, will be listed here.";

function row(id: string, more: Partial<RequestRow> = {}): RequestRow {
  return {
    request_id: id,
    app: { name: "Survey chat", deleted: false },
    status: "done",
    reason: null,
    backup: false,
    default_model: null,
    tokens_in: 994,
    tokens_out: 426,
    real_cost: "0.0003124",
    demo_cost: null,
    took_ms: 1240,
    sent_at: new Date(NOW.getTime() - 120_000).toISOString(),
    ...more,
  };
}

const list = (requests: RequestRow[], more = false, price_list = "real") => answer({ price_list, more, requests });
// A first page also says how many there are.
const counted = (count: number, requests: RequestRow[], more = false, count_is_more = false) =>
  answer({ price_list: "real", more, requests, count, count_is_more });

function requests(replies: Record<string, Reply[]>) {
  return gateway({ "/api/me": [answer(ADMIN)], ...replies });
}

const searchBox = () => screen.getByRole("textbox", { name: "Search requests" });

const NO_MATCH = "No requests match";

fakeTimersForEachTest(NOW);

describe("Requests page", () => {
  it("shows each request with v5's columns", async () => {
    const id = "survey-chat_20261223_145800_8f3k";
    requests({ "/api/requests": [list([row(id)])] });
    await open("/requests");

    expect(columns()).toEqual(["Request", "Status", "Tokens", "Cost", "Took", "Time", ""]);
    expect(rows()).toEqual([
      ["SSurvey chatsurvey-chat_20…0_8f3k", "Done", "994 → 426", "$0.0003", "1.2 s", "2 min ago"],
    ]);
    expect(screen.getByTitle(id)).toBeInTheDocument();
    expect(screen.getByTitle("23 Dec 2026, 14:58:00")).toHaveTextContent("2 min ago");
    expect(screen.queryByText("Demo prices")).not.toBeInTheDocument();
  });

  it("shows ten mixed requests as ten rows, in the gateway's order", async () => {
    const refusedRow = { status: "refused", reason: "over budget for OpenAI", tokens_in: null, tokens_out: null, real_cost: null, took_ms: null } as const;
    const failedRow = { status: "failed", reason: "provider failed", tokens_in: 0, tokens_out: 0, real_cost: "0.00", took_ms: null } as const;
    const ten = [...Array(10).keys()].map((n) => row(`r${n}`, n % 3 === 1 ? refusedRow : n % 3 === 2 ? failedRow : {}));
    requests({ "/api/requests": [list(ten)] });
    await open("/requests");

    expect(rows()).toHaveLength(10);
    expect(rows().map((cells) => cells[0])).toEqual(ten.map((request) => `SSurvey chat${request.request_id}`));
    expect(rows()[1].slice(1, 5)).toEqual(["Refusedover budget for OpenAI", "—", "—", "—"]);
    expect(rows()[2].slice(1, 5)).toEqual(["Failedprovider failed", "0 → 0", "$0.0000", "—"]);
  });

  it("shows an unknown key, a deleted app, a backup, a running request and short numbers", async () => {
    requests({
      "/api/requests": [
        list([
          row("a", { app: null, status: "refused", reason: "invalid key" }),
          row("b", { app: { name: "Old pilot app", deleted: true } }),
          row("c", { backup: true, tokens_in: 1420, tokens_out: 2_150_000, took_ms: 840, real_cost: "0.00004" }),
          row("d", { status: "started", tokens_in: null, tokens_out: null, real_cost: null, took_ms: null }),
        ]),
      ],
    });
    await open("/requests");

    expect(rows()[0].slice(0, 2)).toEqual(["?unknown keya", "Refusedinvalid key"]);
    expect(rows()[1][0]).toBe("OOld pilot app (deleted)b");
    expect(rows()[2].slice(1, 5)).toEqual(["DoneBackup", "1.4k → 2.15M", "<$0.0001", "840 ms"]);
    expect(rows()[3].slice(1, 5)).toEqual(["Running", "—", "—", "—"]);
    expect(screen.getAllByText("Done")[0]).toHaveClass("pill", "ok");
    expect(screen.getByText("Running")).toHaveClass("pill", "blue");
  });

  it("says which requests named no model, and what the default was", async () => {
    requests({ "/api/requests": [list([row("a", { default_model: "claude-haiku-5-5" }), row("b")])] });
    await open("/requests");

    expect(rows().map((cells) => cells[1])).toEqual(["Donedefault · claude-haiku-5-5", "Done"]);
  });

  it("says the prices are demo, and marks a cost that only has its real one", async () => {
    requests({
      "/api/requests": [
        list([row("a", { demo_cost: "0.1562" }), row("b"), row("c", { real_cost: null })], false, "demo"),
      ],
    });
    await open("/requests");

    expect(screen.getByText("Demo prices")).toBeInTheDocument();
    expect(columns()[3]).toBe("Cost (demo)");
    expect(rows().map((cells) => cells[3])).toEqual(["$0.1562", "$0.0003 real", "—"]);
  });

  it("adds the next ones with Load more, asking from the last row, until there are none", async () => {
    const fetch = requests({
      "/api/requests": [list([row("a"), row("b")], true)],
      "/api/requests?before=b": [list([row("c")], true)],
      "/api/requests?before=c": [list([row("d")])],
    });
    await open("/requests");

    await press("Load more");
    expect(rows()).toHaveLength(3);
    await press("Load more");

    expect(rows().map((cells) => cells[0])).toEqual(["SSurvey chata", "SSurvey chatb", "SSurvey chatc", "SSurvey chatd"]);
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(callsTo(fetch, "/api/requests?before=b")).toHaveLength(1);
  });

  it("keeps the rows and says why when Load more fails", async () => {
    requests({
      "/api/requests": [list([row("a")], true)],
      "/api/requests?before=a": [refused(400, "bad_request", "before: there is no such request")],
    });
    await open("/requests");

    await press("Load more");

    expect(rows()).toHaveLength(1);
    expect(screen.getByText("before: there is no such request")).toBeInTheDocument();
  });

  it("says so when there are no requests yet", async () => {
    requests({ "/api/requests": [list([])] });
    await open("/requests");

    expect(heading("No requests yet")).toBeInTheDocument();
    expect(screen.getByText(EMPTY)).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows it's loading, then that the gateway can't be reached, and tries again", async () => {
    const first = held();
    requests({ "/api/requests": [first.reply, list([row("a")])] });
    await open("/requests");
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();

    await first.release(() => new Response("", { status: 502 }));
    expect(heading("Can't reach the gateway")).toBeInTheDocument();

    await press("Try again");
    expect(rows()).toHaveLength(1);
  });

  it("searches after typing stops, and shows what the gateway finds, also with Load more", async () => {
    const fetch = requests({
      "/api/requests": [list([row("a")])],
      "/api/requests?search=old+reply": [list([row("y")], true)],
      "/api/requests?search=old+reply&before=y": [list([row("z")])],
    });
    await open("/requests");

    await search("Search requests", " old reply ");
    expect(rows().map((cells) => cells[0])).toEqual(["SSurvey chaty"]);
    await press("Load more");

    expect(rows().map((cells) => cells[0])).toEqual(["SSurvey chaty", "SSurvey chatz"]);
    expect(callsTo(fetch, "/api/requests?search=old+reply&before=y")).toHaveLength(1);
    expect(window.location.search).toBe("");
  });

  it("says when nothing matches, keeps the words, and lists everything again once they're gone", async () => {
    requests({ "/api/requests": [list([row("a")])], "/api/requests?search=zebra": [list([])] });
    await open("/requests");

    await search("Search requests", "zebra");
    expect(screen.getByRole("cell", { name: NO_MATCH })).toBeInTheDocument();
    expect(screen.queryByText("No requests yet")).not.toBeInTheDocument();
    expect(searchBox()).toHaveValue("zebra");

    await search("Search requests", "");
    expect(rows()).toHaveLength(1);
    expect(screen.queryByText(NO_MATCH)).not.toBeInTheDocument();
  });

  it("says nothing about a search before its answer is there, and drops an older one that comes late", async () => {
    const first = held();
    const second = held();
    requests({
      "/api/requests": [list([])],
      "/api/requests?search=a": [first.reply],
      "/api/requests?search=ab": [second.reply],
    });
    await open("/requests");

    // The empty list on screen isn't this search's answer.
    await search("Search requests", "a");
    expect(screen.queryByText("No requests yet")).not.toBeInTheDocument();
    expect(screen.queryByText(NO_MATCH)).not.toBeInTheDocument();

    await search("Search requests", "ab");
    await second.release(list([row("newer")]));
    await first.release(list([row("older")]));

    expect(rows().map((cells) => cells[0])).toEqual(["SSurvey chatnewer"]);
  });

  it("keeps the search box and its words while the list is loading and when it can't be reached", async () => {
    const first = held();
    requests({
      "/api/requests": [first.reply],
      "/api/requests?search=zebra": [() => new Response("", { status: 502 }), list([row("a")])],
    });
    await open("/requests");
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();

    await search("Search requests", "zebra");
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    expect(searchBox()).toHaveValue("zebra");

    await press("Try again");
    expect(rows()).toHaveLength(1);
    expect(searchBox()).toHaveValue("zebra");
  });
});

describe("Requests in groups", () => {
  const byApp = (groups: object[], more = false) => answer({ price_list: "real", more, groups });
  const survey = { app: { id: 1, name: "Survey chat", deleted: false }, requests: 61 };
  const unknown = { app: null, requests: 2 };
  const old = { app: { id: 2, name: "Old pilot app", deleted: true }, requests: 1 };

  const pickBy = (name: string) => pickFrom("Grouping", name);
  const groupNames = () => screen.queryAllByRole("heading", { level: 2 }).map((line) => line.textContent);
  const group = (name: string) => screen.getByRole("button", { name: new RegExp(`^${name}`) });
  const openGroup = async (name: string) => {
    fireEvent.click(group(name));
    await pass();
  };

  it("lists the apps with their numbers, all closed, and opens one to its requests", async () => {
    const calls = requests({
      "/api/requests": [list([row("a")])],
      "/api/requests/groups?by=app": [byApp([survey, unknown, old])],
      "/api/requests?app=1": [list([row("s1")], true)],
      "/api/requests?app=1&before=s1": [list([row("s2")])],
      "/api/requests?app=none": [list([row("u1", { app: null })])],
    });
    await open("/requests");
    await pickBy("By app");

    expect(groupNames()).toEqual(["Survey chat61", "Unknown key2", "Old pilot app(deleted)1"]);
    expect(rows()).toEqual([]);
    expect(group("Survey chat")).toHaveAttribute("aria-expanded", "false");

    await openGroup("Survey chat");
    expect(group("Survey chat")).toHaveAttribute("aria-expanded", "true");
    expect(rows().map((cells) => cells[0])).toEqual(["SSurvey chats1"]);
    await press("Load more");
    expect(rows().map((cells) => cells[0])).toEqual(["SSurvey chats1", "SSurvey chats2"]);

    await openGroup("Unknown key");
    expect(callsTo(calls, "/api/requests?app=none")).toHaveLength(1);
    await openGroup("Survey chat");
    expect(rows()).toHaveLength(1);
  });

  it("groups by provider, with those no provider was tried for", async () => {
    requests({
      "/api/requests": [list([row("a")])],
      "/api/requests/groups?by=provider": [
        byApp([
          { provider: null, requests: 1204 },
          { provider: "northwind", requests: 3 },
        ]),
      ],
      "/api/requests?provider=none": [list([row("n1")])],
    });
    await open("/requests");
    await pickBy("By provider");

    expect(groupNames()).toEqual(["No provider1,204", "Northwind AI3"]);
    await openGroup("No provider");
    expect(rows()).toHaveLength(1);
  });

  it("closes the open groups for a new search, and searches inside one that is opened again", async () => {
    const calls = requests({
      "/api/requests": [list([row("a")])],
      "/api/requests/groups?by=app": [byApp([survey, unknown])],
      "/api/requests/groups?by=app&search=developer%3Araj": [byApp([survey])],
      "/api/requests?app=1": [list([row("s1")])],
      "/api/requests?app=1&search=developer%3Araj": [list([row("s2")])],
      "/api/requests/groups?by=app&search=giraffe": [byApp([])],
    });
    await open("/requests");
    await pickBy("By app");
    await openGroup("Survey chat");

    await search("Search requests", "developer:raj");
    expect(groupNames()).toEqual(["Survey chat61"]);
    expect(group("Survey chat")).toHaveAttribute("aria-expanded", "false");
    expect(callsTo(calls, "/api/requests?app=1&search=developer%3Araj")).toHaveLength(0);

    await openGroup("Survey chat");
    expect(rows().map((cells) => cells[0])).toEqual(["SSurvey chats2"]);

    await search("Search requests", "giraffe");
    expect(groupNames()).toEqual([]);
    expect(screen.getByText(NO_MATCH)).toBeInTheDocument();
    expect(callsTo(calls, "/api/requests/groups?by=app&search=giraffe")).toHaveLength(1);
  });

  it("asks for more apps from the start, so that one that moved up is there too", async () => {
    requests({
      "/api/requests": [list([row("a")])],
      "/api/requests/groups?by=app": [byApp([survey, unknown], true)],
      // "Old pilot app" has overtaken both meanwhile.
      "/api/requests/groups?by=app&show=100": [byApp([{ ...old, requests: 70 }, survey, unknown])],
    });
    await open("/requests");
    await pickBy("By app");
    await press("Load more");

    expect(groupNames()).toEqual(["Old pilot app(deleted)70", "Survey chat61", "Unknown key2"]);
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("says inside a group that its requests can't be loaded, and tries again", async () => {
    requests({
      "/api/requests": [list([row("a")])],
      "/api/requests/groups?by=app": [byApp([survey])],
      "/api/requests?app=1": [refused(500, "unreachable", "x"), list([row("s1")])],
    });
    await open("/requests");
    await pickBy("By app");
    await openGroup("Survey chat");

    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    await press("Try again");
    expect(rows()).toHaveLength(1);
  });

  it("closes the open groups for another grouping", async () => {
    requests({
      "/api/requests": [list([row("a")])],
      "/api/requests/groups?by=app": [byApp([survey])],
      "/api/requests?app=1": [list([row("s1")])],
    });
    await open("/requests");
    await pickBy("By app");
    await openGroup("Survey chat");

    await pickBy("All");
    await pickBy("By app");

    expect(group("Survey chat")).toHaveAttribute("aria-expanded", "false");
  });

  it("keeps the pick, the open groups and how many are shown when the page is opened again", async () => {
    requests({
      "/api/requests": [list([row("a")])],
      "/api/requests/groups?by=app": [byApp([survey], true)],
      "/api/requests/groups?by=app&show=100": [byApp([survey, old])],
      "/api/requests?app=2": [list([row("s1")])],
      "/api/audit": [answer({ records: [], total: 0, more: false })],
      "/api/audit?timeframe=week": [answer({ records: [], total: 0, more: false })],
      "/api/audit/filters": [answer({ who: [], kinds: [], gateway: false })],
    });
    await open("/requests");
    await pickBy("By app");
    await press("Load more");
    await openGroup("Old pilot app");

    await followInMenu("Audit");
    await followInMenu("Requests");

    expect(group("Old pilot app")).toHaveAttribute("aria-expanded", "true");
    expect(rows()).toHaveLength(1);
  });
});

describe("Requests by status, and how many", () => {
  const groupsOf = (count: number, groups: object[]) =>
    answer({ price_list: "real", more: false, groups, count, count_is_more: false });
  const survey = (requests: number) => ({ app: { id: 1, name: "Survey chat", deleted: false }, requests });
  const howMany = () => screen.queryByText(/^[\d,]+\+? requests?$/)?.textContent ?? "";
  const pickStatus = (name: string) => pickFrom("Status", name);
  const ids = () => rows().map((cells) => cells[0]);

  it("offers each status, and keeps to the one picked until Any status is picked again", async () => {
    const failed = row("f", { status: "failed" });
    const calls = requests({
      "/api/requests": [counted(2, [row("a"), failed])],
      "/api/requests?status=failed": [counted(1, [failed])],
      "/api/requests?status=done": [counted(1, [row("a")])],
      "/api/requests?status=refused": [counted(0, [])],
      "/api/requests?status=started": [counted(0, [])],
    });
    await open("/requests");
    expect(howMany()).toBe("2 requests");

    await pickStatus("Failed");
    expect(ids()).toEqual(["SSurvey chatf"]);
    expect(howMany()).toBe("1 request");

    for (const name of ["Answered", "Refused", "Running"]) await pickStatus(name);
    expect(callsTo(calls, "/api/requests?status=done")).toHaveLength(1);
    expect(callsTo(calls, "/api/requests?status=refused")).toHaveLength(1);
    expect(callsTo(calls, "/api/requests?status=started")).toHaveLength(1);

    await pickStatus("Any status");
    expect(ids()).toEqual(["SSurvey chata", "SSurvey chatf"]);
  });

  it("says a status with nothing in it matches nothing, not that there are no requests yet", async () => {
    requests({ "/api/requests": [counted(1, [row("a")])], "/api/requests?status=refused": [counted(0, [])] });
    await open("/requests");

    await pickStatus("Refused");

    expect(screen.getByRole("cell", { name: NO_MATCH })).toBeInTheDocument();
    expect(screen.queryByText("No requests yet")).not.toBeInTheDocument();
    expect(howMany()).toBe("0 requests");
  });

  it("writes a number from 1,000 on as 1,000+, and keeps it through Load more", async () => {
    requests({
      "/api/requests": [counted(1000, [row("a")], true, true)],
      "/api/requests?before=a": [list([row("b")])],
    });
    await open("/requests");
    expect(howMany()).toBe("1,000+ requests");

    await press("Load more");

    expect(rows()).toHaveLength(2);
    expect(howMany()).toBe("1,000+ requests");
  });

  it("goes together with the search, also with Load more", async () => {
    const calls = requests({
      "/api/requests": [counted(3, [row("a")])],
      "/api/requests?search=app%3Asurvey": [counted(2, [row("b")])],
      "/api/requests?search=app%3Asurvey&status=failed": [counted(51, [row("c")], true)],
      "/api/requests?search=app%3Asurvey&status=failed&before=c": [list([row("d")])],
    });
    await open("/requests");

    await search("Search requests", "app:survey");
    await pickStatus("Failed");
    await press("Load more");

    expect(ids()).toEqual(["SSurvey chatc", "SSurvey chatd"]);
    expect(howMany()).toBe("51 requests");
    expect(callsTo(calls, "/api/requests?search=app%3Asurvey&status=failed&before=c")).toHaveLength(1);
  });

  it("says no number for a search before its answer is there", async () => {
    const next = held();
    requests({ "/api/requests": [counted(7, [row("a")])], "/api/requests?status=failed": [next.reply] });
    await open("/requests");

    await pickStatus("Failed");
    expect(howMany()).toBe("");

    await next.release(counted(1, [row("f")]));
    expect(howMany()).toBe("1 request");
  });

  it("narrows the groups, closes the open ones, and narrows one that is opened again", async () => {
    const calls = requests({
      "/api/requests": [counted(61, [row("a")])],
      "/api/requests/groups?by=app": [groupsOf(61, [survey(61)])],
      "/api/requests/groups?by=app&status=failed": [groupsOf(2, [survey(2)])],
      "/api/requests?app=1": [counted(61, [row("s1")])],
      "/api/requests?app=1&status=failed": [counted(2, [row("f1")], true)],
      "/api/requests?app=1&status=failed&before=f1": [list([row("f2")])],
    });
    await open("/requests");
    await pickFrom("Grouping", "By app");
    expect(howMany()).toBe("61 requests");
    fireEvent.click(screen.getByRole("button", { name: /^Survey chat/ }));
    await pass();

    await pickStatus("Failed");
    expect(howMany()).toBe("2 requests");
    expect(screen.getByRole("button", { name: /^Survey chat/ })).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(screen.getByRole("button", { name: /^Survey chat/ }));
    await pass();
    await press("Load more");

    expect(ids()).toEqual(["SSurvey chatf1", "SSurvey chatf2"]);
    expect(callsTo(calls, "/api/requests?app=1&status=failed&before=f1")).toHaveLength(1);
  });

  it("keeps the status when the page is opened again", async () => {
    requests({
      "/api/requests": [counted(2, [row("a"), row("b")])],
      "/api/requests?status=failed": [counted(1, [row("f")])],
      "/api/audit": [answer({ records: [], total: 0, more: false })],
      "/api/audit?timeframe=week": [answer({ records: [], total: 0, more: false })],
      "/api/audit/filters": [answer({ who: [], kinds: [], gateway: false })],
    });
    await open("/requests");
    await pickStatus("Failed");

    await followInMenu("Audit");
    await followInMenu("Requests");

    expect(screen.getByRole("combobox", { name: "Status" })).toHaveTextContent("Failed");
    expect(ids()).toEqual(["SSurvey chatf"]);
  });
});

describe("Requests from a link that searches, as an alert's", () => {
  const failing = { key: "provider_failing:openai", kind: "provider_failing", provider: "openai" };
  const LINK = "OpenAI keeps failing Its 5 newest tries failed.";
  const SEARCHED = "/api/requests?search=Provider%3Aopenai";

  function linked(...found: Reply[]) {
    return requests({
      "/api/requests": [counted(2, [row("a"), row("f", { status: "failed" })])],
      "/api/requests?status=refused": [counted(0, [])],
      "/api/requests?search=hello&status=refused": [counted(0, [])],
      "/api/requests/groups?by=provider&search=hello&status=refused": [
        answer({ price_list: "real", more: false, groups: [], count: 0, count_is_more: false }),
      ],
      [SEARCHED]: found,
      "/api/alerts": [answer({ alerts: [failing], more: 0 })],
    });
  }

  async function followAlert() {
    await press("Notifications, 1 alert");
    await pass(50);
    await follow(LINK);
    await pass(500);
  }

  const ids = () => rows().map((cells) => cells[0]);

  function expectSearched() {
    expect(searchBox()).toHaveValue("Provider:openai");
    expect(screen.getByRole("combobox", { name: "Status" })).toHaveTextContent("Any status");
    expect(screen.getByRole("combobox", { name: "Grouping" })).toHaveTextContent("All");
    expect(window.location.search).toBe("");
  }

  it("searches the provider, with any status and not grouped, whatever was picked before", async () => {
    linked(counted(1, [row("b", { backup: true })]));
    await open("/requests");
    await pickFrom("Status", "Refused");
    await search("Search requests", "hello");
    await pickFrom("Grouping", "By provider");

    await followAlert();

    expectSearched();
    expect(ids()).toEqual(["SSurvey chatb"]);
  });

  it("asks again each time the link is followed on the page", async () => {
    const calls = linked(counted(1, [row("b")]), counted(2, [row("c"), row("b")]));
    await open("/requests?search=Provider:openai");
    await pass(500);
    expectSearched();
    expect(ids()).toEqual(["SSurvey chatb"]);

    await followAlert();

    expect(callsTo(calls, SEARCHED)).toHaveLength(2);
    expect(ids()).toEqual(["SSurvey chatc", "SSurvey chatb"]);
    expectSearched();
  });
});
