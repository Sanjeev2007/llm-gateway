// Tasks 66, 80, 176 and 177: one request's page, inside the whole app with a stand-in gateway.
import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RequestDetails, RequestPart, RequestStep } from "../api";
import {
  ADMIN,
  answer,
  callsTo,
  columns,
  fakeTimersForEachTest,
  follow,
  followInMenu,
  gateway,
  heading,
  held,
  open,
  pass,
  popUps,
  press,
  refused,
  unreachable,
  VIEWER,
  type Reply,
  whereAmI,
} from "../test-gateway";

const NOW = new Date(2026, 11, 23, 15, 0, 0);
const ID = "survey-chat_20261223_145800_8f3k";
const NOTHING_USED = "No tokens used: the request stopped before reaching a provider.";

const amounts = (tokens: number | null, real: string | null, demo: string | null = null) => ({ tokens, real, demo });
const UNKNOWN = amounts(null, null);

function part(more: Partial<RequestPart> = {}): RequestPart {
  return {
    provider: "openai",
    model: "gpt-6-luna",
    failed: false,
    failure_kind: null,
    error: null,
    running: false,
    input: amounts(994, "0.0000994", "0.0497"),
    output: amounts(426, "0.000213", "0.1065"),
    total: amounts(1420, "0.0003124", "0.1562"),
    ...more,
  };
}

function details(more: Partial<RequestDetails> = {}): RequestDetails {
  return {
    request_id: ID,
    app: { id: 1, name: "Survey chat", deleted: false },
    key_start: "gw_8f3k…",
    key_cancelled: false,
    sent_at: new Date(NOW.getTime() - 120_000).toISOString(),
    status: "done",
    reason: null,
    took_ms: 1240,
    backup: false,
    default_model: null,
    backup_reason: null,
    messages: [
      { role: "system", content: "Ask one short question at a time." },
      { role: "user", content: "I prescribe it mostly for patients over 60." },
    ],
    prompt: null,
    reply: "Thank you. Roughly what share stay on it?",
    real_cost: "0.0003124",
    demo_cost: "0.1562",
    parts: [part()],
    steps: [],
    ...more,
  };
}

const nothingCharged = { took_ms: null, reply: null, real_cost: null, demo_cost: null, parts: [] };

function request(replies: Record<string, Reply[]>, me: object = ADMIN) {
  return gateway({ "/api/me": [answer(me)], ...replies });
}

async function openRequest(more: Partial<RequestDetails> = {}, me: object = ADMIN) {
  request({ [`/api/requests/${ID}`]: [answer(details(more))] }, me);
  return open(`/requests/${ID}`);
}

/** A fact of the strip at the top: its value, then the quieter line under it. */
function fact(label: string) {
  const cell = screen.getByText(label, { selector: ".facts .l" }).parentElement!;
  return [...cell.children].slice(1).map((line) => line.textContent);
}

const tableRows = () =>
  screen
    .getAllByRole("row")
    .slice(1)
    .map((row) => [...row.querySelectorAll("td")].map((cell) => cell.textContent));

const titles = () => screen.getAllByRole("heading", { level: 1 }).map((title) => title.textContent);

const reasons = () => [...document.querySelectorAll(".reason")].map((box) => box.textContent);

const shownText = (selector: string) => [...document.querySelectorAll(selector)].map((box) => box.textContent);

fakeTimersForEachTest(NOW);
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("A request's page", () => {
  it("says that the app's default answered a request that named no model", async () => {
    await openRequest(details({ default_model: "gpt-6-luna" }));

    expect(fact("Answered by")).toEqual(["OpenAI", "default · gpt-6-luna"]);
  });

  it.each([
    ["refused", [], "No provider", "stopped before one was called"],
    ["failed", [part()], "Nobody", "OpenAI was tried"],
  ] as const)("keeps what happened to a %s request that named no model", async (status, parts, who, what) => {
    await openRequest(details({ default_model: "gpt-6-luna", status, parts: [...parts] }));

    expect(fact("Answered by")).toEqual([who, `default · gpt-6-luna · ${what}`]);
  });

  it("opens with a click on its row in the list", async () => {
    const { demo_cost, real_cost, took_ms, sent_at, status, reason, backup } = details();
    const row = { request_id: ID, app: { name: "Survey chat", deleted: false }, tokens_in: 994, tokens_out: 426 };
    const rest = { demo_cost, real_cost, took_ms, sent_at, status, reason, backup };
    request({
      "/api/requests": [answer({ price_list: "demo", more: false, requests: [{ ...row, ...rest }] })],
      [`/api/requests/${ID}`]: [answer(details())],
    });
    await open("/requests");

    fireEvent.click(screen.getByRole("cell", { name: "994 → 426" }));
    await pass();

    expect(window.location.pathname).toBe(`/requests/${ID}`);
    expect(fact("Request ID")[0]).toBe(ID);
  });

  it("shows the facts at the top", async () => {
    await openRequest();

    expect(whereAmI()).toHaveTextContent(`Requests/${ID}`);
    expect(fact("App")).toEqual(["Survey chat"]);
    expect(fact("Key")).toEqual(["gw_8f3k…Show key"]);
    expect(fact("Time")).toEqual(["23 Dec 2026, 14:58:00", "2 min ago"]);
    expect(fact("Status")).toEqual(["Done"]);
    expect(fact("Answered by")).toEqual(["OpenAI", "gpt-6-luna"]);
    expect(fact("Took")).toEqual(["1.2 s"]);
    expect(fact("Cost (demo)")).toEqual(["$0.1562", "real $0.0003"]);
    expect(screen.getByText("Demo prices")).toBeInTheDocument();
    expect(reasons()).toEqual([]);
  });

  it("shows each message with its role, and the reply", async () => {
    await openRequest();

    expect(shownText(".messages .role")).toEqual(["system", "user"]);
    expect(shownText(".codebox")).toEqual([
      "Ask one short question at a time.",
      "I prescribe it mostly for patients over 60.",
      "Thank you. Roughly what share stay on it?",
    ]);
  });

  it("shows a prompt and a reply as text, never as HTML", async () => {
    await openRequest({ messages: null, prompt: "<img src=x onerror=alert(1)>", reply: "<b>bold</b>" });

    expect(shownText(".codebox")).toEqual(["<img src=x onerror=alert(1)>", "<b>bold</b>"]);
    expect(document.querySelector(".codebox :is(img, b)")).toBeNull();
  });

  it("shows the input, output and total of a part, for demo and real", async () => {
    await openRequest();

    expect(tableRows()).toEqual([
      ["OpenAI · gpt-6-lunareply complete"],
      ["Input", "994", "$0.0497", "<$0.0001"],
      ["Output", "426", "$0.1065", "$0.0002"],
      ["Total", "1,420", "$0.1562", "$0.0003"],
    ]);
  });

  it("has no demo column or tag for a request made with real prices", async () => {
    const real = part({ input: amounts(100, "0.01"), output: amounts(20, "0.02"), total: amounts(120, "0.03") });
    await openRequest({ demo_cost: null, real_cost: "0.03", parts: [real] });

    expect(columns()).toEqual(["", "Tokens", "Real"]);
    expect(tableRows()[3]).toEqual(["Total", "120", "$0.0300"]);
    expect(fact("Cost")).toEqual(["$0.0300"]);
    expect(screen.queryByText("Demo prices")).not.toBeInTheDocument();
  });

  it("keeps the demo total when its split can't be worked out", async () => {
    await openRequest({
      parts: [part({ input: amounts(994, "0.0001", null), output: amounts(426, "0.0002", null) })],
    });

    expect(tableRows()[1]).toEqual(["Input", "994", "—", "$0.0001"]);
    expect(tableRows()[3]).toEqual(["Total", "1,420", "$0.1562", "$0.0003"]);
  });

  it("says which provider the backup was, and why", async () => {
    await openRequest({
      backup: true,
      backup_reason: "OpenAI was marked down",
      parts: [part({ provider: "anthropic", model: "claude-haiku-5-5" })],
    });

    expect(reasons()).toEqual(["Answered by the backup. OpenAI was marked down, so the request went to Anthropic."]);
    expect(fact("Status")).toEqual(["DoneBackup"]);
    expect(fact("Answered by")).toEqual(["Anthropic", "claude-haiku-5-5"]);
  });

  it("shows both parts of a request that has two", async () => {
    const failed = part({
      model: null,
      failed: true,
      failure_kind: "hiccup",
      error: "500 server error",
      total: amounts(0, "0.00", "0.00"),
    });
    await openRequest({
      backup: true,
      backup_reason: "OpenAI failed",
      parts: [failed, part({ provider: "anthropic", model: "claude-haiku-5-5" })],
    });

    expect(tableRows().map((cells) => cells[0])).toEqual([
      "OpenAISmall hiccup · 500 server error: no tokens, nothing chargedOpenAI failed, tried Anthropic",
      "Anthropic · claude-haiku-5-5reply complete",
      "Input",
      "Output",
      "Total",
    ]);
    expect(reasons()).toEqual(["Answered by the backup. OpenAI failed, so the request went to Anthropic."]);
  });

  it("says that a failed try was tried again", async () => {
    const failed = part({ model: null, failed: true, failure_kind: "hiccup", error: "500", total: amounts(0, "0.00") });
    await openRequest({ parts: [failed, part()] });

    expect(tableRows()[0]).toEqual([
      "OpenAISmall hiccup · 500: no tokens, nothing chargedOpenAI failed, tried it again",
    ]);
    expect(tableRows()[1]).toEqual(["OpenAI · gpt-6-lunareply complete"]);
  });

  it("shows why a request was refused, and that no tokens were used", async () => {
    await openRequest({ ...nothingCharged, status: "refused", reason: "over budget for OpenAI" });

    expect(reasons()).toEqual(["Refused: over budget for OpenAI."]);
    expect(tableRows()).toEqual([[NOTHING_USED]]);
    expect(fact("Answered by")).toEqual(["No provider", "stopped before one was called"]);
    expect(fact("Took")).toEqual(["—"]);
    expect(fact("Cost")).toEqual(["—", "nothing charged"]);
    expect(shownText(".codebox").at(-1)).toBe("No reply: over budget for OpenAI");
  });

  it("shows why a request failed", async () => {
    const nothing = amounts(0, "0.00", "0.00");
    await openRequest({
      status: "failed",
      reason: "provider failed",
      reply: null,
      took_ms: null,
      real_cost: "0.00",
      demo_cost: "0.00",
      parts: [part({ model: null, failed: true, failure_kind: "hiccup", error: "500 server error", total: nothing })],
    });

    expect(reasons()).toEqual(["Failed: provider failed."]);
    expect(fact("Answered by")).toEqual(["Nobody", "OpenAI was tried"]);
    expect(fact("Cost (demo)")).toEqual(["$0.0000", "real $0.0000"]);
    expect(tableRows()).toEqual([["OpenAISmall hiccup · 500 server error: no tokens, nothing charged"]]);
    expect(shownText(".codebox").at(-1)).toBe("No reply: provider failed");
  });

  it("shows a request that's still running", async () => {
    await openRequest({
      status: "started",
      reply: null,
      took_ms: null,
      real_cost: null,
      demo_cost: null,
      parts: [part({ running: true, input: UNKNOWN, output: UNKNOWN, total: UNKNOWN })],
    });

    expect(fact("Status")).toEqual(["Running"]);
    expect(fact("Answered by")).toEqual(["Waiting for OpenAI", "gpt-6-luna"]);
    expect(fact("Took")).toEqual(["—", "still running"]);
    expect(fact("Cost")).toEqual(["—", "not known yet"]);
    expect(tableRows()).toEqual([["OpenAI · gpt-6-lunastill running, cost not known yet"]]);
    expect(shownText(".codebox").at(-1)).toBe("No reply: still running");
  });

  it("says so when a try's tokens and cost aren't known", async () => {
    const stopped = part({ failed: true, error: "gateway crashed", input: UNKNOWN, output: UNKNOWN, total: UNKNOWN });
    await openRequest({
      status: "failed",
      reason: "gateway crashed",
      reply: null,
      real_cost: null,
      demo_cost: null,
      parts: [stopped],
    });

    expect(tableRows()).toEqual([["OpenAI · gpt-6-lunagateway crashed: tokens and cost not known"]]);
    expect(fact("Cost")).toEqual(["—", "not known"]);
  });

  it("marks a deleted app and a cancelled key", async () => {
    await openRequest({ app: { id: 2, name: "Old pilot app", deleted: true }, key_cancelled: true });

    expect(fact("App")).toEqual(["Old pilot appDeleted"]);
    expect(fact("Key")).toEqual(["gw_8f3k…Show key", "cancelled"]);
    // A deleted app's page is still there.
    expect(screen.getByRole("link", { name: "Old pilot app" })).toHaveAttribute("href", "/apps/2");
  });

  it("links the app's name to its page", async () => {
    await openRequest();

    expect(screen.getByRole("link", { name: "Survey chat" })).toHaveAttribute("href", "/apps/1");
  });

  it("links the provider that answered to all of its usage, also when one of its models was picked there", async () => {
    const { demo_cost, real_cost, took_ms, sent_at, status, reason, backup, app } = details();
    const row = { request_id: ID, app, tokens_in: 994, tokens_out: 426, demo_cost, real_cost, took_ms };
    const usage = "/api/usage?timeframe=month&provider=openai";
    const fetch = request({
      "/api/requests": [
        answer({ price_list: "demo", more: false, requests: [{ ...row, sent_at, status, reason, backup }] }),
      ],
      [`/api/requests/${ID}`]: [answer(details())],
      [`${usage}&model=gpt-6-luna`]: [unreachable],
      [usage]: [unreachable],
    });
    await open("/usage?provider=openai&model=gpt-6-luna");
    await followInMenu("Requests");
    fireEvent.click(screen.getByRole("cell", { name: "994 → 426" }));
    await pass();

    await follow("OpenAI");

    expect(window.location.pathname + window.location.search).toBe("/usage?provider=openai");
    expect(callsTo(fetch, usage)).toHaveLength(1);
  });

  it("links to the backup's usage when the backup answered", async () => {
    await openRequest({ backup: true, parts: [part({ failed: true }), part({ provider: "anthropic" })] });

    expect(screen.getByRole("link", { name: "Anthropic" })).toHaveAttribute("href", "/usage?provider=anthropic");
  });

  it.each([
    ["refused", []],
    ["failed", [part({ failed: true })]],
    ["started", [part({ running: true })]],
  ] as const)("has no link to a provider for a %s request, which nobody answered", async (status, parts) => {
    await openRequest({ status, parts: [...parts] });

    expect(document.querySelector('.facts a[href^="/usage"]')).toBeNull();
  });

  it("shows an unknown key", async () => {
    await openRequest({ ...nothingCharged, app: null, key_start: null, status: "refused", reason: "invalid key" });

    expect(fact("App")).toEqual(["unknown key"]);
    expect(screen.queryByRole("link", { name: "unknown key" })).not.toBeInTheDocument();
    expect(fact("Key")).toEqual(["Not recognised"]);
  });

  it("copies the request ID and says so", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    await openRequest();

    await press("Copy request ID");

    expect(writeText).toHaveBeenCalledWith(ID);
    expect(screen.getByText("Copied")).toBeInTheDocument();
  });

  it.each([
    ["is refused", { writeText: () => Promise.reject(new Error("NotAllowedError")) }],
    ["isn't there at all", undefined],
  ])("says so when copying %s", async (_, clipboard) => {
    vi.stubGlobal("navigator", { ...navigator, clipboard });
    await openRequest();

    await press("Copy request ID");

    expect(screen.getByText("Couldn't copy. Select the ID and copy it yourself.")).toBeInTheDocument();
    expect(screen.queryByText("Copied")).not.toBeInTheDocument();
  });

  it("is the same for a viewer, but without the button for the key", async () => {
    await openRequest({}, VIEWER);

    expect(fact("App")).toEqual(["Survey chat"]);
    expect(fact("Key")).toEqual(["gw_8f3k…"]);
    expect(screen.getByRole("button", { name: "Copy request ID" })).toBeInTheDocument();
  });

  it("says when there's no such request, with a link to Requests", async () => {
    request({
      "/api/requests/nothing": [refused(404, "not_found", "There is no such request")],
      "/api/requests": [answer({ price_list: "real", more: false, requests: [] })],
    });
    await open("/requests/nothing");

    expect(heading("Request not found")).toBeInTheDocument();
    expect(whereAmI()).toHaveTextContent("Requests/Not found");
    fireEvent.click(screen.getByRole("link", { name: "Go to Requests" }));
    await pass();
    expect(heading("No requests yet")).toBeInTheDocument();
  });

  it("says the same for an address the gateway has no answer of its own for", async () => {
    const noSuchAddress = () => Response.json({ detail: "Not Found" }, { status: 404 });
    request({ "/api/requests/a%2Fb": [noSuchAddress] });
    await open("/requests/a%2Fb");

    expect(heading("Request not found")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Requests" })).toBeInTheDocument();
  });

  it("shows it's loading, then that the gateway can't be reached, and tries again", async () => {
    const first = held();
    request({ [`/api/requests/${ID}`]: [first.reply, answer(details())] });
    await open(`/requests/${ID}`);
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();
    expect(titles()).toEqual(["Request"]);

    await first.release(() => new Response("", { status: 502 }));
    expect(titles()).toEqual(["Can't reach the gateway"]);

    await press("Try again");
    expect(titles()).toEqual([ID]);
    expect(fact("App")).toEqual(["Survey chat"]);
  });
});

/** A step that began `after` ms after the request arrived. A check, or with the name "try" a try. */
function step(name: RequestStep["name"], after: number, ms: number | null, more: Partial<RequestStep> = {}): RequestStep {
  const sent = Date.parse(details().sent_at);
  return {
    kind: name === "try" ? "try" : "check",
    name,
    provider: name === "key" || name === "limits" ? null : "openai",
    model: name === "try" ? "gpt-6-luna" : null,
    started_at: new Date(sent + after).toISOString(),
    ms,
    passed: true,
    why: null,
    ...more,
  };
}

const LET_THROUGH = [step("key", 0, 2), step("limits", 2, 0)];
const ANSWERED = [...LET_THROUGH, step("reserve", 3, 4), step("try", 8, 1225), step("settle", 1234, 5)];

/** Each row of the steps: what a screen reader and the eye get, then how long. */
const stepRows = () =>
  within(screen.getByRole("list", { name: "Steps" }))
    .getAllByRole("listitem")
    .map((row) => [row.querySelector(".what")!.textContent, row.querySelector(".ms")!.textContent]);

const bars = () => [...document.querySelectorAll<HTMLElement>(".steps .track")].map((track) => track.firstElementChild);

describe("The key of a request", () => {
  const FULL_KEY = "gw_8f3kQ2mZ7xVbN4tRcW9a";
  const SHOW = `/api/requests/${ID}/key/show`;

  function openWith(shown: Reply, more: Partial<RequestDetails> = {}) {
    const fetch = request({
      [`/api/requests/${ID}`]: [answer(details(more))],
      "/api/requests": [answer({ price_list: "demo", more: false, requests: [] })],
      [SHOW]: [shown],
    });
    return open(`/requests/${ID}`).then(() => fetch);
  }

  it("is shown in full by a click, also a cancelled one, and hidden by another", async () => {
    const fetch = await openWith(answer({ key: FULL_KEY }), { key_cancelled: true });
    expect(callsTo(fetch, SHOW)).toHaveLength(0);

    await press("Show key");

    expect(fact("Key")).toEqual([`${FULL_KEY}Hide key`, "cancelled"]);
    expect(popUps()).toHaveTextContent("Key shown · this look is saved in the audit");

    await press("Hide key");

    expect(fact("Key")).toEqual(["gw_8f3k…Show key", "cancelled"]);
    expect(callsTo(fetch, SHOW)).toHaveLength(1);
  });

  it("is hidden again after leaving the page", async () => {
    await openWith(answer({ key: FULL_KEY }));
    await press("Show key");

    await followInMenu("Requests");
    expect(screen.queryByText(FULL_KEY)).not.toBeInTheDocument();
    act(() => window.history.back());
    await pass(100);

    expect(fact("Key")).toEqual(["gw_8f3k…Show key"]);
  });

  it("stays hidden when the gateway refuses, which is said", async () => {
    await openWith(refused(500, "key_unreadable", "This key can't be shown"), { key_start: null });

    await press("Show key");

    expect(popUps()).toHaveTextContent("This key can't be shown");
    expect(fact("Key")).toEqual(["—Show key"]);
  });

  it("has no button when the key is unknown", async () => {
    await openRequest({ ...nothingCharged, app: null, key_start: null, status: "refused", reason: "invalid key" });

    expect(screen.queryByRole("button", { name: "Show key" })).not.toBeInTheDocument();
  });
});

describe("A request's steps", () => {
  it("are listed in order, each passed, with how long it took", async () => {
    await openRequest({ steps: ANSWERED });

    expect(stepRows()).toEqual([
      ["Passed: Receivedfrom Survey chat", ""],
      ["Passed: Key check", "2 ms"],
      ["Passed: Limits", "<1 ms"],
      ["Passed: Reserve money · OpenAI", "4 ms"],
      ["Passed: OpenAI · gpt-6-lunareply complete", "1.2 s"],
      ["Passed: Settle cost · OpenAI", "5 ms"],
      ["Passed: Replysent after 1.2 s", ""],
    ]);
    expect(screen.getByText("Out of 1.2 s")).toBeInTheDocument();
  });

  it("have their bars on one time scale", async () => {
    await openRequest({ took_ms: 1000, steps: [step("key", 0, 250), step("limits", 250, 750)] });

    const places = bars().map((bar) => bar && [(bar as HTMLElement).style.left, (bar as HTMLElement).style.width]);
    expect(places).toEqual([null, ["0%", "25%"], ["25%", "75%"], null]);
  });

  it("show both providers' tries, and why it switched", async () => {
    const failed = { provider: "openai" as const, passed: false, why: "OpenAI went silent, tried Anthropic" };
    const backup = { provider: "anthropic" as const };
    await openRequest({
      steps: [
        ...LET_THROUGH,
        step("reserve", 3, 4),
        step("try", 8, 10_000, { ...failed, model: null }),
        step("settle", 10_010, 3),
        step("reserve", 10_013, 2, backup),
        step("try", 10_016, 900, { ...backup, model: "claude-haiku-5-5" }),
        step("settle", 10_920, 4, backup),
      ],
    });

    expect(stepRows().slice(3, 9)).toEqual([
      ["Passed: Reserve money · OpenAI", "4 ms"],
      ["Failed: OpenAIOpenAI went silent, tried Anthropic", "10.0 s"],
      ["Passed: Settle cost · OpenAI", "3 ms"],
      ["Passed: Reserve money · Anthropic", "2 ms"],
      ["Passed: Anthropic · claude-haiku-5-5reply complete", "900 ms"],
      ["Passed: Settle cost · Anthropic", "4 ms"],
    ]);
  });

  it("show how long it waited before it tried the same provider again", async () => {
    const why = "OpenAI had a small hiccup, tried it again";
    await openRequest({
      steps: [
        ...LET_THROUGH,
        step("reserve", 3, 4),
        step("try", 8, 100, { passed: false, why }),
        step("settle", 610, 3),
        step("reserve", 613, 2),
        step("try", 616, 500),
        step("settle", 1120, 4),
      ],
    });

    expect(stepRows()[5]).toEqual(["Waited: Wait before trying again", "502 ms"]);
    expect(stepRows().filter(([what]) => what!.startsWith("Waited"))).toHaveLength(1);
  });

  it.each([
    ["the provider was marked down meanwhile", [step("reserve", 613, 2, { provider: "anthropic" })]],
    [
      "there was no money for the retry",
      [
        step("reserve", 613, 2, { passed: false, why: "not enough left to try OpenAI again" }),
        step("reserve", 615, 2, { provider: "anthropic" }),
      ],
    ],
  ])("show the wait also when %s", async (_, after) => {
    await openRequest({
      status: "failed",
      reason: "no budget",
      steps: [
        ...LET_THROUGH,
        step("reserve", 3, 4),
        step("try", 8, 100, { passed: false, why: "OpenAI had a small hiccup" }),
        step("settle", 610, 3),
        ...after,
      ],
    });

    expect(stepRows()[5]).toEqual(["Waited: Wait before trying again", "502 ms"]);
  });

  it("of a request a crash cut off show that its cost was never settled", async () => {
    await openRequest({
      status: "failed",
      reason: "gateway crashed",
      reply: null,
      took_ms: null,
      steps: [
        ...LET_THROUGH,
        step("reserve", 3, 4),
        step("try", 8, null, { passed: false, why: "the gateway crashed during it" }),
      ],
    });

    expect(stepRows().slice(4)).toEqual([
      ["Failed: OpenAI · gpt-6-lunathe gateway crashed during it", "—"],
      ["Not reached: Settle costnot reached", ""],
      ["Failed: Replyno reply", ""],
    ]);
  });

  it("keep their bars inside the scale when the clock jumped", async () => {
    await openRequest({
      took_ms: 1000,
      steps: [...LET_THROUGH, step("try", -3_600_000, 500), step("settle", 7_200_000, -3_600_000)],
    });

    for (const bar of bars().filter(Boolean) as HTMLElement[]) {
      const [left, width] = [parseFloat(bar.style.left), parseFloat(bar.style.width)];
      expect(left).toBeGreaterThanOrEqual(0);
      expect(width).toBeGreaterThanOrEqual(0);
      expect(left + width).toBeLessThanOrEqual(100);
    }
  });

  it("of a running request have a scale that goes to now", async () => {
    // It arrived 2 minutes ago, so a check of 1 second is a sliver of the scale.
    vi.spyOn(Date, "now").mockReturnValue(NOW.getTime());
    await openRequest({ status: "started", reply: null, took_ms: null, steps: [step("key", 0, 1000)] });

    expect(parseFloat((bars()[1] as HTMLElement).style.width)).toBeCloseTo(100 / 120);
  });

  it("end at the check that blocked it, and say what was never reached", async () => {
    const why = "too many requests: requests per minute";
    await openRequest({
      ...nothingCharged,
      status: "refused",
      reason: why,
      steps: [step("key", 0, 2), step("limits", 2, 3, { passed: false, why })],
    });

    expect(stepRows()).toEqual([
      ["Passed: Receivedfrom Survey chat", ""],
      ["Passed: Key check", "2 ms"],
      [`Failed: Limits${why}`, "3 ms"],
      ["Not reached: Reserve moneynot reached", ""],
      ["Not reached: Providernot reached", ""],
      ["Not reached: Settle costnot reached", ""],
      ["Failed: Replyno reply", ""],
    ]);
  });

  it("show what a refused request never reached, also when no check failed", async () => {
    await openRequest({ ...nothingCharged, status: "refused", reason: "bad request", steps: [step("key", 0, 2)] });

    const skipped = stepRows().filter(([what]) => what!.startsWith("Not reached"));
    expect(skipped.map(([what]) => what)).toEqual([
      "Not reached: Limitsnot reached",
      "Not reached: Reserve moneynot reached",
      "Not reached: Providernot reached",
      "Not reached: Settle costnot reached",
    ]);
    expect(stepRows().at(-1)).toEqual(["Failed: Replyno reply: bad request", ""]);
  });

  it("end at a backup's reserve that failed", async () => {
    const why = "no budget for Anthropic";
    await openRequest({
      status: "failed",
      reason: why,
      reply: null,
      took_ms: null,
      steps: [
        ...LET_THROUGH,
        step("reserve", 3, 4),
        step("try", 8, 100, { passed: false, why: "OpenAI went silent" }),
        step("settle", 110, 3),
        step("reserve", 113, 2, { passed: false, why, provider: null }),
      ],
    });

    expect(stepRows().slice(6).map(([what]) => what)).toEqual([
      `Failed: Reserve money${why}`,
      "Not reached: Providernot reached",
      "Not reached: Settle costnot reached",
      "Failed: Replyno reply",
    ]);
  });

  it("say that only part of a reply was written, if it broke off", async () => {
    const why = "the app hung up";
    await openRequest({
      status: "failed",
      reason: why,
      reply: "How often do",
      took_ms: null,
      steps: [...LET_THROUGH, step("reserve", 3, 4), step("try", 8, 100, { passed: false, why }), step("settle", 110, 3)],
    });

    expect(stepRows().slice(4).map(([what]) => what)).toEqual([
      `Failed: OpenAI · gpt-6-luna${why}`,
      "Passed: Settle cost · OpenAI",
      "Failed: Replyonly part of it",
    ]);
    expect(screen.getByText("How often do")).toBeInTheDocument();
  });

  it("show a try that's still waiting for its reply", async () => {
    await openRequest({
      status: "started",
      reply: null,
      took_ms: null,
      steps: [...LET_THROUGH, step("reserve", 3, 4), step("try", 8, null, { passed: null })],
    });

    expect(stepRows().slice(4)).toEqual([
      ["Running: OpenAI · gpt-6-lunawaiting for the reply", "—"],
      ["Running: Replynot there yet", ""],
    ]);
    expect(screen.getByText("Still running")).toBeInTheDocument();
    // Its bar reaches the end, and is long enough to be seen.
    const running = bars()[4] as HTMLElement;
    expect(parseFloat(running.style.left) + parseFloat(running.style.width)).toBe(100);
    expect(parseFloat(running.style.width)).toBeGreaterThanOrEqual(10);
  });

  it("of a request from before they were saved say so, instead of showing empty steps", async () => {
    await openRequest({ steps: [] });

    expect(
      screen.getByText("This request is from before the gateway saved its steps. Its tries are under Tokens and cost."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Steps" })).not.toBeInTheDocument();
  });

  it("of an old refused request don't point at tries it never had", async () => {
    await openRequest({ ...nothingCharged, status: "refused", reason: "invalid key", steps: [] });

    expect(screen.getByText("This request is from before the gateway saved its steps.")).toBeInTheDocument();
  });
});
