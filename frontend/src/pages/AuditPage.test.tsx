// Task 43: the Audit page, inside the whole app with a stand-in gateway.
import { toast } from "@ui-sdk/react/toast";
import { act, fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ADMIN,
  answer,
  callsTo,
  gateway,
  heading,
  held,
  open,
  pass,
  press,
  refused,
  unreachable,
  type Reply,
} from "../test-gateway";

const CHOICES = { who: ["asha", "tom"], kinds: ["Person"], gateway: true };
const EMPTY = "Every change to apps, budgets, keys or people will be recorded here.";

function record(id: number, more: object = {}) {
  return {
    id,
    when: "2026-12-20T14:30:00+05:30",
    who: "asha",
    kind: "Person",
    what: `Removed person${id}`,
    from: "approved",
    to: "removed",
    ...more,
  };
}

/** A list answer of the records with these ids. */
const list = (ids: number[], total = ids.length) => answer({ records: ids.map((id) => record(id)), total });

function audit(replies: Record<string, Reply[]>) {
  return gateway({
    "/api/me": [answer(ADMIN)],
    "/api/audit/filters": [answer(CHOICES)],
    "/api/audit": [list([2, 1])],
    ...replies,
  });
}

/** Each row's "What", top to bottom. */
const listed = () => screen.queryAllByRole("row").slice(1).map((row) => row.querySelectorAll("td")[3]?.textContent);

async function pick(label: string, choice: string) {
  fireEvent.click(screen.getByRole("combobox", { name: label }));
  await pass(50);
  fireEvent.click(screen.getByRole("option", { name: choice }));
  await pass(500);
}

async function typeDate(label: string, value: string) {
  const input = screen.getByRole("textbox", { name: label });
  act(() => input.focus());
  fireEvent.change(input, { target: { value } });
  fireEvent.keyDown(input, { key: "Enter" });
  await pass();
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  act(() => toast.dismiss());
  vi.useRealTimers();
});

describe("Audit page", () => {
  it("shows the five columns, and the gateway where nobody did it", async () => {
    audit({ "/api/audit": [answer({ records: [record(2), record(1, { who: null, from: null, to: null })], total: 2 })] });
    await open("/audit");
    expect(screen.getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual([
      "When", "Who", "Kind", "What", "Change",
    ]);
    const cells = screen.getAllByRole("row").slice(1).map((row) => [...row.querySelectorAll("td")].map((td) => td.textContent));
    expect(cells[0]?.slice(1)).toEqual(["asha", "Person", "Removed person2", "approved → removed"]);
    expect(cells[0]?.[0]).toMatch(/^20 Dec \d\d:\d\d$/);
    expect(cells[1]?.slice(1)).toEqual(["gateway", "Person", "Removed person1", ""]);
    expect(screen.getByText("2 entries")).toBeInTheDocument();
  });

  it("shows a change that has only a new value, or only an old one", async () => {
    const records = [record(2, { from: null, to: "$30.00" }), record(1, { from: "$50.00", to: null })];
    audit({ "/api/audit": [answer({ records, total: 2 })] });
    await open("/audit");
    const changes = screen.getAllByRole("row").slice(1).map((row) => row.querySelectorAll("td")[4]?.textContent);
    expect(changes).toEqual(["— → $30.00", "$50.00 → —"]);
  });

  it("sends each filter, and goes back to anyone", async () => {
    const fetch = audit({
      "/api/audit?who=tom": [list([2])],
      "/api/audit?who=tom&kind=Person": [list([2])],
      "/api/audit?who=tom&kind=Person&from=2026-12-14": [list([2])],
      "/api/audit?who=tom&kind=Person&from=2026-12-14&to=2026-12-20": [list([])],
      "/api/audit?kind=Person&from=2026-12-14&to=2026-12-20": [list([1])],
      "/api/audit?who=&kind=Person&from=2026-12-14&to=2026-12-20": [list([3])],
    });
    await open("/audit");
    await pick("Who", "tom");
    await pick("Kind of change", "Person");
    await typeDate("From date", "14/12/2026");
    await typeDate("To date", "20/12/2026");
    expect(screen.getByText("Nothing matches these filters")).toBeInTheDocument();
    expect(screen.getByText("0 entries")).toBeInTheDocument();
    await pick("Who", "Anyone");
    expect(listed()).toEqual(["Removed person1"]);
    await pick("Who", "The gateway");
    expect(listed()).toEqual(["Removed person3"]);
    expect(callsTo(fetch, "/api/audit?who=&kind=Person&from=2026-12-14&to=2026-12-20")).toHaveLength(1);
  });

  it("offers the gateway only when it has a record", async () => {
    audit({ "/api/audit/filters": [answer({ ...CHOICES, gateway: false })] });
    await open("/audit");
    fireEvent.click(screen.getByRole("combobox", { name: "Who" }));
    await pass(50);
    expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual(["Anyone", "asha", "tom"]);
  });

  it("adds the older records with Load more, until there are no more", async () => {
    audit({
      "/api/audit": [list([5, 4], 5)],
      "/api/audit?before=4": [list([3, 2], 5)],
      "/api/audit?before=2": [list([1], 5)],
    });
    await open("/audit");
    expect(screen.getByText("2 of 5 entries")).toBeInTheDocument();
    await press("Load more");
    expect(screen.getByText("4 of 5 entries")).toBeInTheDocument();
    await press("Load more");
    expect(listed()).toEqual([5, 4, 3, 2, 1].map((id) => `Removed person${id}`));
    expect(screen.getByText("5 entries")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("takes Load more away at the end, also when a record arrived meanwhile", async () => {
    audit({ "/api/audit": [list([3, 2], 3)], "/api/audit?before=2": [list([1], 4)] });
    await open("/audit");
    await press("Load more");
    expect(screen.getByText("3 entries")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("starts from the top after a filter change, and ignores late answers to the old filter", async () => {
    const older = held();
    const toms = held();
    audit({
      "/api/audit": [list([5, 4], 5)],
      "/api/audit?before=4": [older.reply],
      "/api/audit?who=tom": [toms.reply],
      "/api/audit?who=asha": [list([9])],
    });
    await open("/audit");
    await press("Load more");
    await pick("Who", "tom");
    await pick("Who", "asha");
    await older.release(list([3, 2], 5));
    await toms.release(list([7]));
    expect(listed()).toEqual(["Removed person9"]);
    expect(screen.getByText("1 entry")).toBeInTheDocument();
  });

  it.each([
    ["Try again", "Load more"],
    ["Load more", "Try again"],
  ])("leaves no records out when %s and then %s are pressed", async (one, other) => {
    const again = held();
    const older = held();
    audit({
      "/api/audit": [list([5, 4], 5), again.reply],
      "/api/audit/filters": [unreachable, answer(CHOICES)],
      "/api/audit?before=4": [older.reply],
      "/api/audit?before=6": [list([5, 4], 7)],
    });
    await open("/audit");
    await press(one);
    await press(other);
    await older.release(list([3, 2], 5));
    await again.release(list([7, 6], 7)); // two records arrived meanwhile
    expect(listed()).toEqual([7, 6].map((id) => `Removed person${id}`));
    await press("Load more");
    expect(listed()).toEqual([7, 6, 5, 4].map((id) => `Removed person${id}`));
  });

  it("keeps the new filter's older records when an old filter's answer comes late", async () => {
    const older = held();
    audit({
      "/api/audit": [list([5, 4], 5)],
      "/api/audit?before=4": [older.reply],
      "/api/audit?who=tom": [list([9], 2)],
      "/api/audit?who=tom&before=9": [list([8], 2)],
    });
    await open("/audit");
    await press("Load more");
    await pick("Who", "tom");
    await press("Load more");
    await older.release(list([3, 2], 5));
    expect(listed()).toEqual(["Removed person9", "Removed person8"]);
  });

  it("adds the older records once when Load more is pressed twice", async () => {
    const one = held();
    const two = held();
    audit({ "/api/audit": [list([5, 4], 5)], "/api/audit?before=4": [one.reply, two.reply] });
    await open("/audit");
    await press("Load more");
    await press("Load more");
    await one.release(list([3, 2], 5));
    await two.release(list([3, 2], 5));
    expect(listed()).toEqual([5, 4, 3, 2].map((id) => `Removed person${id}`));
  });

  it("says in a pop-up when Load more can't reach the gateway, and keeps the list", async () => {
    audit({ "/api/audit": [list([5], 2)], "/api/audit?before=5": [unreachable] });
    await open("/audit");
    await press("Load more");
    expect(document.querySelector('[data-slot="toast"]')).toHaveTextContent("Can't reach the gateway");
    expect(listed()).toEqual(["Removed person5"]);
  });

  it("says when nothing has changed yet", async () => {
    audit({ "/api/audit": [list([])] });
    await open("/audit");
    expect(screen.getByText(EMPTY)).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 }).map((title) => title.textContent)).toEqual(["Audit"]);
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("shows the loading look until the records come", async () => {
    const records = held();
    audit({ "/api/audit": [records.reply] });
    await open("/audit");
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();
    await records.release(list([1]));
    expect(screen.queryByRole("status", { name: "Loading" })).not.toBeInTheDocument();
    expect(listed()).toEqual(["Removed person1"]);
  });

  it("can try again when the gateway can't be reached", async () => {
    audit({ "/api/audit": [unreachable, list([1])], "/api/audit/filters": [unreachable, answer(CHOICES)] });
    await open("/audit");
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    await press("Try again");
    expect(listed()).toEqual(["Removed person1"]);
    fireEvent.click(screen.getByRole("combobox", { name: "Who" }));
    await pass(50);
    expect(screen.getByRole("option", { name: "tom" })).toBeInTheDocument();
  });

  it("says when only the filter choices can't be loaded, and can try again", async () => {
    audit({ "/api/audit/filters": [unreachable, answer(CHOICES)] });
    await open("/audit");
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    await press("Try again");
    expect(heading("Can't reach the gateway")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("combobox", { name: "Who" }));
    await pass(50);
    expect(screen.getByRole("option", { name: "tom" })).toBeInTheDocument();
  });

  it("shows the gateway's message for another refusal", async () => {
    audit({ "/api/audit": [refused(403, "not_allowed", "Only admins can do this")] });
    await open("/audit");
    expect(screen.getByText("Only admins can do this")).toBeInTheDocument();
  });

  it("doesn't ask the gateway for the audit when a viewer types its address", async () => {
    const fetch = audit({ "/api/me": [answer({ ...ADMIN, role: "viewer" })] });
    await open("/audit");
    expect(heading("Only admins can see the audit")).toBeInTheDocument();
    expect(fetch.mock.calls.map(([path]) => path)).toEqual(["/api/me"]);
  });
});
