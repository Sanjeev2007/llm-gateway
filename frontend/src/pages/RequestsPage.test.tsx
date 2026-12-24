// Tasks 65 and 131: the Requests page and its search, inside the whole app with a stand-in gateway.
import { toast } from "@ui-sdk/react/toast";
import { act, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RequestRow } from "../api";
import { ADMIN, answer, callsTo, gateway, heading, held, open, pass, press, refused, type, type Reply } from "../test-gateway";

const NOW = new Date(2026, 11, 23, 15, 0, 0);
const EMPTY = "Every request an app sends, including refused ones, will be listed here.";

function row(id: string, more: Partial<RequestRow> = {}): RequestRow {
  return {
    request_id: id,
    app: { name: "Survey chat", deleted: false },
    status: "done",
    reason: null,
    backup: false,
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

function requests(replies: Record<string, Reply[]>) {
  return gateway({ "/api/me": [answer(ADMIN)], ...replies });
}

/** Each row's cells but the arrow, top to bottom. */
const rows = () =>
  screen
    .queryAllByRole("row")
    .slice(1)
    .map((line) => [...line.querySelectorAll("td")].slice(0, -1).map((cell) => cell.textContent));

const columns = () => screen.getAllByRole("columnheader").map((cell) => cell.textContent);

const searchBox = () => screen.getByRole("textbox", { name: "Search requests" });

/** Types in the search box and waits until it has searched. */
async function search(words: string) {
  type("Search requests", words);
  await pass(500);
}

const NO_MATCH = "No requests match";

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
});

afterEach(() => {
  act(() => toast.dismiss());
  vi.useRealTimers();
});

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
    expect(rows()[3].slice(1, 5)).toEqual(["Started", "—", "—", "—"]);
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

    await search(" old reply ");
    expect(rows().map((cells) => cells[0])).toEqual(["SSurvey chaty"]);
    await press("Load more");

    expect(rows().map((cells) => cells[0])).toEqual(["SSurvey chaty", "SSurvey chatz"]);
    expect(callsTo(fetch, "/api/requests?search=old+reply&before=y")).toHaveLength(1);
    expect(window.location.search).toBe("");
  });

  it("says when nothing matches, keeps the words, and lists everything again once they're gone", async () => {
    requests({ "/api/requests": [list([row("a")])], "/api/requests?search=zebra": [list([])] });
    await open("/requests");

    await search("zebra");
    expect(screen.getByRole("cell", { name: NO_MATCH })).toBeInTheDocument();
    expect(screen.queryByText("No requests yet")).not.toBeInTheDocument();
    expect(searchBox()).toHaveValue("zebra");

    await search("");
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
    await search("a");
    expect(screen.queryByText("No requests yet")).not.toBeInTheDocument();
    expect(screen.queryByText(NO_MATCH)).not.toBeInTheDocument();

    await search("ab");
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

    await search("zebra");
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    expect(searchBox()).toHaveValue("zebra");

    await press("Try again");
    expect(rows()).toHaveLength(1);
    expect(searchBox()).toHaveValue("zebra");
  });
});
