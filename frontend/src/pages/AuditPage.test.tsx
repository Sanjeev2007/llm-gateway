// Tasks 43, 133 and 134: the Audit page, inside the whole app with a stand-in gateway.
import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  ADMIN,
  answer,
  callsTo,
  columns,
  fakeTimersForEachTest,
  gateway,
  heading,
  held,
  open,
  pass,
  pickFrom,
  press,
  refused,
  search,
  typeDate,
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

const WEEK = "/api/audit?timeframe=week";

/** A list answer of the records with these ids. */
const list = (ids: number[], total = ids.length, more = total > ids.length) =>
  answer({ records: ids.map((id) => record(id)), total, more });

function audit(replies: Record<string, Reply[]>) {
  return gateway({
    "/api/me": [answer(ADMIN)],
    "/api/audit/filters": [answer(CHOICES)],
    [WEEK]: [list([2, 1])],
    ...replies,
  });
}

/** Each row's "What", top to bottom. */
const listed = () => screen.queryAllByRole("row").slice(1).map((row) => row.querySelectorAll("td")[3]?.textContent);

// A day of the records' year: from the next one on, "When" would say the year too.
fakeTimersForEachTest(new Date("2026-12-23T12:00:00Z"));

describe("Audit page", () => {
  it("shows the five columns, and the gateway where nobody did it", async () => {
    audit({ [WEEK]: [answer({ records: [record(2), record(1, { who: null, from: null, to: null })], total: 2, more: false })] });
    await open("/audit");
    expect(columns()).toEqual([
      "When", "Who", "Kind", "What", "Change",
    ]);
    const cells = screen.getAllByRole("row").slice(1).map((row) => [...row.querySelectorAll("td")].map((td) => td.textContent));
    expect(cells[0]?.slice(1)).toEqual(["asha", "Person", "Removed person2", "approved → removed"]);
    expect(cells[0]?.[0]).toMatch(/^20 Dec \d\d:\d\d$/);
    expect(cells[1]?.slice(1)).toEqual(["gateway", "Person", "Removed person1", ""]);
    expect(screen.getByText("2 entries")).toBeInTheDocument();
  });

  it("gives each kind of change its own colour, and one it doesn't know none", async () => {
    const tones = {
      Budget: "ok",
      "Key looked at": "warn",
      "Outage switch": "bad",
      Person: "blue",
      App: "violet",
      Developer: "teal",
      Key: "pink",
      "Fake provider": "",
      "Something new": "",
    };
    const records = Object.keys(tones).map((kind, i) => record(99 - i, { kind }));
    audit({ [WEEK]: [answer({ records, total: records.length, more: false })] });

    await open("/audit");

    const tags = [...document.querySelectorAll("td .pill")].map((tag) => [tag.textContent, tag.className]);
    expect(tags).toEqual(Object.entries(tones).map(([kind, tone]) => [kind, `pill ${tone}`]));
  });

  it("shows a change that has only a new value, or only an old one", async () => {
    const records = [record(2, { from: null, to: "$30.00" }), record(1, { from: "$50.00", to: null })];
    audit({ [WEEK]: [answer({ records, total: 2, more: false })] });
    await open("/audit");
    const changes = screen.getAllByRole("row").slice(1).map((row) => row.querySelectorAll("td")[4]?.textContent);
    expect(changes).toEqual(["— → $30.00", "$50.00 → —"]);
  });

  it("opens on the last week, in the place of the From and To boxes", async () => {
    audit({});
    await open("/audit");
    expect(screen.getByRole("combobox", { name: "Timeframe" })).toHaveTextContent("1 week");
    expect(screen.queryByRole("textbox", { name: "From date" })).not.toBeInTheDocument();
    expect(listed()).toEqual(["Removed person2", "Removed person1"]);
  });

  it("searches together with the filters, keeps the search in Load more, and goes back when it's emptied", async () => {
    const found = "/api/audit?who=tom&search=marked+down&timeframe=week";
    const fetch = audit({
      "/api/audit?who=tom&timeframe=week": [list([6, 5], 9)],
      [found]: [list([4, 3], 3)],
      [`${found}&before=3`]: [list([1], 3)],
    });
    await open("/audit");
    await pickFrom("Who", "tom");
    await search("Search the audit", " marked down ");
    expect(listed()).toEqual(["Removed person4", "Removed person3"]);
    expect(screen.getByText("2 of 3 entries")).toBeInTheDocument();
    await press("Load more");
    expect(listed()).toEqual([4, 3, 1].map((id) => `Removed person${id}`));
    expect(screen.getByText("3 entries")).toBeInTheDocument();
    await search("Search the audit", "");
    expect(listed()).toEqual(["Removed person6", "Removed person5"]);
    expect(callsTo(fetch, "/api/audit?who=tom&timeframe=week")).toHaveLength(2);
  });

  it("says that nothing matches a search, and keeps what's typed while the list is asked and can't be reached", async () => {
    const none = held();
    audit({
      "/api/audit?search=zebra&timeframe=week": [none.reply],
      "/api/audit?search=zebras&timeframe=week": [unreachable],
    });
    await open("/audit");
    const box = screen.getByRole("textbox", { name: "Search the audit" });
    await search("Search the audit", "zebra");
    expect(listed()).toEqual(["Removed person2", "Removed person1"]); // the older list, until the answer
    await none.release(list([]));
    expect(screen.getByText("Nothing matches these filters")).toBeInTheDocument();
    expect(screen.getByText("0 entries")).toBeInTheDocument();
    await search("Search the audit", "zebras");
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    expect(box).toBeInTheDocument();
    expect(box).toHaveValue("zebras");
  });

  it("sends each filter with the timeframe, and goes back to anyone", async () => {
    const custom = "timeframe=custom&from=2026-12-14&to=2026-12-20";
    const fetch = audit({
      "/api/audit?who=tom&timeframe=week": [list([2])],
      "/api/audit?who=tom&kind=Person&timeframe=week": [list([2])],
      [`/api/audit?who=tom&kind=Person&${custom}`]: [list([])],
      [`/api/audit?kind=Person&${custom}`]: [list([1])],
      [`/api/audit?who=&kind=Person&${custom}`]: [list([3])],
      "/api/audit?who=&kind=Person&timeframe=hour": [list([4])],
    });
    await open("/audit");
    await pickFrom("Who", "tom");
    await pickFrom("Kind of change", "Person");
    await pickFrom("Timeframe", "Custom");
    await typeDate("From date", "14/12/2026");
    await typeDate("To date", "20/12/2026");
    expect(screen.getByText("Nothing matches these filters")).toBeInTheDocument();
    expect(screen.getByText("0 entries")).toBeInTheDocument();
    await pickFrom("Who", "Anyone");
    expect(listed()).toEqual(["Removed person1"]);
    await pickFrom("Who", "The gateway");
    expect(listed()).toEqual(["Removed person3"]);
    expect(callsTo(fetch, `/api/audit?who=&kind=Person&${custom}`)).toHaveLength(1);
    await pickFrom("Timeframe", "Last hour");
    expect(listed()).toEqual(["Removed person4"]);
  });

  it("starts from the top after another timeframe, and ignores late answers to the old one", async () => {
    const older = held();
    const day = held();
    audit({
      [WEEK]: [list([5, 4], 5)],
      "/api/audit?timeframe=week&before=4": [older.reply],
      "/api/audit?timeframe=day": [day.reply],
      "/api/audit?timeframe=month": [list([9, 8], 3)],
      "/api/audit?timeframe=month&before=8": [list([7], 3, false)],
    });
    await open("/audit");
    await press("Load more");
    await pickFrom("Timeframe", "1 day");
    await pickFrom("Timeframe", "1 month");
    await older.release(list([3, 2], 5));
    await day.release(list([6]));
    expect(listed()).toEqual(["Removed person9", "Removed person8"]);
    await press("Load more");
    expect(listed()).toEqual([9, 8, 7].map((id) => `Removed person${id}`));
  });

  it("keeps the timeframe of the page's address", async () => {
    audit({ "/api/audit?timeframe=month": [list([7])] });
    await open("/audit?timeframe=month");
    expect(listed()).toEqual(["Removed person7"]);
  });

  it.each(["/audit?from=2026-12-14&to=2026-12-20", "/audit?timeframe=custom&from=nonsense"])(
    "opens %s on the last week",
    async (address) => {
      audit({});
      await open(address);
      expect(listed()).toEqual(["Removed person2", "Removed person1"]);
    }
  );

  it("says when the timeframe has no entries but the audit does, and keeps the filters", async () => {
    audit({ [WEEK]: [list([])], "/api/audit?timeframe=month": [list([1])] });
    await open("/audit");
    expect(screen.getByText("Nothing changed in this timeframe")).toBeInTheDocument();
    expect(screen.getByText("0 entries")).toBeInTheDocument();
    expect(screen.queryByText(EMPTY)).not.toBeInTheDocument();
    await pickFrom("Timeframe", "1 month");
    expect(listed()).toEqual(["Removed person1"]);
  });

  it("keeps the words of the list shown while another filter is asked", async () => {
    const toms = held();
    audit({ [WEEK]: [list([])], "/api/audit?who=tom&timeframe=week": [toms.reply] });
    await open("/audit");
    await pickFrom("Who", "tom");
    expect(screen.getByText("Nothing changed in this timeframe")).toBeInTheDocument();
    await toms.release(list([]));
    expect(screen.getByText("Nothing matches these filters")).toBeInTheDocument();
  });

  it("waits for the choices before saying why the list is empty", async () => {
    const choices = held();
    audit({ [WEEK]: [list([])], "/api/audit/filters": [choices.reply] });
    await open("/audit");
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();
    expect(screen.queryByText("Nothing changed in this timeframe")).not.toBeInTheDocument();
    await choices.release(answer({ who: [], kinds: ["Person"], gateway: false }));
    expect(screen.getByText(EMPTY)).toBeInTheDocument();
  });

  it("takes Load more away when the older records have left the timeframe meanwhile", async () => {
    audit({ [WEEK]: [list([3, 2], 3)], "/api/audit?timeframe=week&before=2": [list([], 2, false)] });
    await open("/audit");
    await press("Load more");
    expect(screen.getByText("2 entries")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("counts what's there as soon as the last page comes, when some have left the timeframe meanwhile", async () => {
    audit({ [WEEK]: [list([5, 4], 5)], "/api/audit?timeframe=week&before=4": [list([3], 5, false)] });
    await open("/audit");
    await press("Load more");
    expect(screen.getByText("3 entries")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("goes by the gateway for Load more, and counts no fewer than shown, when entries change between pages", async () => {
    audit({
      [WEEK]: [list([5, 4], 2, true)],
      "/api/audit?timeframe=week&before=4": [list([3, 2], 2, true)],
      "/api/audit?timeframe=week&before=2": [list([], 2, false)],
    });
    await open("/audit");
    await press("Load more");
    expect(screen.getByText("4 entries")).toBeInTheDocument();
    await press("Load more");
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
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
      [WEEK]: [list([5, 4], 5)],
      "/api/audit?timeframe=week&before=4": [list([3, 2], 5, true)],
      "/api/audit?timeframe=week&before=2": [list([1], 5, false)],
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
    audit({ [WEEK]: [list([3, 2], 3)], "/api/audit?timeframe=week&before=2": [list([1], 4, false)] });
    await open("/audit");
    await press("Load more");
    expect(screen.getByText("3 entries")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("starts from the top after a filter change, and ignores late answers to the old filter", async () => {
    const older = held();
    const toms = held();
    audit({
      [WEEK]: [list([5, 4], 5)],
      "/api/audit?timeframe=week&before=4": [older.reply],
      "/api/audit?who=tom&timeframe=week": [toms.reply],
      "/api/audit?who=asha&timeframe=week": [list([9])],
    });
    await open("/audit");
    await press("Load more");
    await pickFrom("Who", "tom");
    await pickFrom("Who", "asha");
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
      [WEEK]: [list([5, 4], 5), again.reply],
      "/api/audit/filters": [unreachable, answer(CHOICES)],
      "/api/audit?timeframe=week&before=4": [older.reply],
      "/api/audit?timeframe=week&before=6": [list([5, 4], 7, true)],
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
      [WEEK]: [list([5, 4], 5)],
      "/api/audit?timeframe=week&before=4": [older.reply],
      "/api/audit?who=tom&timeframe=week": [list([9], 2)],
      "/api/audit?who=tom&timeframe=week&before=9": [list([8], 2, false)],
    });
    await open("/audit");
    await press("Load more");
    await pickFrom("Who", "tom");
    await press("Load more");
    await older.release(list([3, 2], 5));
    expect(listed()).toEqual(["Removed person9", "Removed person8"]);
  });

  it("adds the older records once when Load more is pressed twice", async () => {
    const one = held();
    const two = held();
    audit({ [WEEK]: [list([5, 4], 5)], "/api/audit?timeframe=week&before=4": [one.reply, two.reply] });
    await open("/audit");
    await press("Load more");
    await press("Load more");
    await one.release(list([3, 2], 5));
    await two.release(list([3, 2], 5));
    expect(listed()).toEqual([5, 4, 3, 2].map((id) => `Removed person${id}`));
  });

  it("says in a pop-up when Load more can't reach the gateway, and keeps the list", async () => {
    audit({ [WEEK]: [list([5], 2)], "/api/audit?timeframe=week&before=5": [unreachable] });
    await open("/audit");
    await press("Load more");
    expect(document.querySelector('[data-slot="toast"]')).toHaveTextContent("Can't reach the gateway");
    expect(listed()).toEqual(["Removed person5"]);
  });

  it("says when nothing has changed yet", async () => {
    audit({ [WEEK]: [list([])], "/api/audit/filters": [answer({ who: [], kinds: ["Person"], gateway: false })] });
    await open("/audit");
    expect(screen.getByText(EMPTY)).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 }).map((title) => title.textContent)).toEqual(["Audit"]);
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("shows the loading look until the records come", async () => {
    const records = held();
    audit({ [WEEK]: [records.reply] });
    await open("/audit");
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();
    await records.release(list([1]));
    expect(screen.queryByRole("status", { name: "Loading" })).not.toBeInTheDocument();
    expect(listed()).toEqual(["Removed person1"]);
  });

  it("can try again when the gateway can't be reached", async () => {
    audit({ [WEEK]: [unreachable, list([1])], "/api/audit/filters": [unreachable, answer(CHOICES)] });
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
    audit({ [WEEK]: [refused(403, "not_allowed", "Only admins can do this")] });
    await open("/audit");
    expect(screen.getByText("Only admins can do this")).toBeInTheDocument();
  });

  it("doesn't ask the gateway for the audit when a viewer types its address", async () => {
    const fetch = audit({ "/api/me": [answer({ ...ADMIN, role: "viewer" })] });
    await open("/audit");
    expect(heading("Only admins can see the audit")).toBeInTheDocument();
    // The bell's alerts are asked on every page.
    expect(fetch.mock.calls.map(([path]) => path)).toEqual(["/api/me", "/api/alerts"]);
  });
});
