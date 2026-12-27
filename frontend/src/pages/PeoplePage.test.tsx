import { act, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { formatWhen } from "../shared/formatWhen";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  fakeTimersForEachTest,
  follow,
  gateway,
  heading,
  held,
  open,
  pass,
  press,
  refused,
  search,
  unreachable,
  followInMenu,
} from "../test-gateway";

const me = { username: "asha", email: "asha@example.com", role: "admin", status: "approved" };
// One list as the gateway answers it.
const part = (people: object[], total = people.length, more = false) => ({ people, total, more });
const LISTS = {
  everyone: { waiting: 1, people: 2, blocked: 1 },
  waiting: part([{ username: "raj", email: "raj@example.com", signed_up_at: "2026-12-20T09:10:00Z" }]),
  people: part([me, { username: "old.sam", email: "sam@example.com", role: "viewer", status: "removed" }]),
  blocked: part([{ username: "eve", email: "eve@example.com", blocked_by: "asha", blocked_at: "2026-12-19T08:00:00Z" }]),
};
const ONLY_ME = { everyone: { waiting: 0, people: 1, blocked: 0 }, waiting: part([]), people: part([me]), blocked: part([]) };

const tile = (title: string, count: number) => new RegExp(`^${title} ?${count}$`);
const list = (title: string) => within(screen.getByRole("heading", { name: title, level: 2 }).closest(".card") as HTMLElement);
const row = (title: string, name: RegExp) => list(title).getByRole("link", { name }).closest("tr")!;

fakeTimersForEachTest();

describe("the People page", () => {
  it("shows the three lists with their counts and columns", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)] });

    await open("/people");

    for (const [title, count, columns] of [
      ["Waiting for approval", "1", ["Username", "Status", "Signed up", ""]],
      ["People", "2", ["Username", "Status", "Role", ""]],
      ["Blocked", "1", ["Username", "Status", "Blocked by", "Blocked on", ""]],
    ] as const) {
      expect(list(title).getByText(count)).toHaveClass("count");
      expect(list(title).getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual(columns);
    }
    expect(row("Waiting for approval", /raj/)).toHaveTextContent(
      `rajraj@example.comWaiting${formatWhen("2026-12-20T09:10:00Z")}`
    );
    expect(row("People", /asha/)).toHaveTextContent("asha@example.comApprovedAdmin");
    expect(row("People", /old\.sam/)).toHaveTextContent("sam@example.comRemovedViewer");
    expect(row("People", /old\.sam/)).toHaveClass("faint");
    expect(list("People").getByText("Approved")).toHaveClass("pill", "ok");
    expect(list("People").getByText("Admin")).toHaveClass("pill", "violet");
    expect(list("People").getByText("Viewer")).toHaveClass("pill", "blue");
    expect(row("Blocked", /eve/)).toHaveTextContent(
      `eve@example.comBlockedasha${formatWhen("2026-12-19T08:00:00Z")}`
    );
  });

  it("asks again when an alert's link is followed on the page", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/people": [answer(ONLY_ME), answer(LISTS)],
      "/api/alerts": [answer({ alerts: [{ key: "waiting", kind: "waiting", waiting: 1 }], more: 0 })],
    });
    await open("/people");

    await press("Notifications, 1 alert");
    await pass(50);
    await follow("1 person is waiting For your approval.");

    expect(row("Waiting for approval", /raj/)).toBeInTheDocument();
  });

  it("shows a dash for a blocked person the audit says nothing about", async () => {
    const dummy = { username: "amy", email: "amy@example.com", blocked_by: null, blocked_at: null };
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer({ ...LISTS, blocked: part([dummy]) })] });

    await open("/people");

    expect(row("Blocked", /amy/)).toHaveTextContent("amy@example.comBlocked——");
  });

  const raj = { username: "raj", email: "raj@example.com", role: "viewer", status: "waiting", recent_changes: [] };

  it.each([
    ["the row", () => screen.getByText("Waiting").click()],
    ["the link", () => screen.getByRole("link", { name: /raj/ }).click()],
  ])("opens the person from %s", async (_, click) => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/people": [answer(LISTS)],
      "/api/people/person?username=raj": [answer(raj)],
    });
    await open("/people");
    const before = window.history.length;

    await act(async () => click());
    await act(() => vi.advanceTimersByTimeAsync(0));

    expect(heading("raj Waiting")).toBeInTheDocument();
    expect(window.history.length).toBe(before + 1);
  });

  it("says Only you so far when nobody else is there, without an invite button", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(ONLY_ME)] });

    await open("/people");

    expect(heading("Only you so far")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Invite/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: tile("People", 1) })).not.toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows loading, then the error, and Try again loads the lists", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [unreachable, answer(LISTS)] });

    await open("/people");
    await press("Try again");

    expect(heading("Blocked")).toBeInTheDocument();
  });

  it.each(["/people", "/people/person?username=raj"])("asks the gateway for nothing when a viewer types %s", async (address) => {
    const fetch = gateway({ "/api/me": [answer(VIEWER)] });

    await open(address);

    expect(heading("Only admins can see people")).toBeInTheDocument();
    // The bell's alerts are asked on every page.
    expect(fetch.mock.calls.map(([path]) => path)).toEqual(["/api/me", "/api/alerts"]);
  });

  it("says so at once to an admin who is now a viewer, also before the menu knows", async () => {
    const me = held();
    gateway({
      "/api/me": [answer(ADMIN), me.reply],
      "/api/people": [refused(403, "not_allowed", "Only admins can do this")],
    });
    await open();

    await follow("People");
    expect(heading("Only admins can see people")).toBeInTheDocument();

    await me.release(answer(VIEWER));
    expect(heading("Only admins can see people")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "People" })).not.toBeInTheDocument();
  });

  it("opens for a viewer who is now an admin, at the next click", async () => {
    gateway({ "/api/me": [answer(VIEWER), answer(ADMIN)], "/api/people": [answer(LISTS)] });
    await open("/people");

    await follow("Go to Live map");
    await follow("People");

    expect(heading("Waiting for approval")).toBeInTheDocument();
  });

  it("goes back to the lists from the sidebar", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)] });
    await open("/usage");

    await follow("People");

    expect(heading("Waiting for approval")).toBeInTheDocument();
  });

  const person = (username: string) => ({ username, email: `${username}@example.com`, role: "viewer", status: "approved" });

  it("shows during a search only the lists with a match", async () => {
    const found = { ...LISTS, waiting: part([]), people: part([person("vic")]), blocked: part([]) };
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)], "/api/people?search=vic": [answer(found)] });
    await open("/people");
    expect(screen.queryByText("No one matches")).not.toBeInTheDocument();

    await search("Search people", "vic");

    expect(row("People", /vic/)).toBeInTheDocument();
    expect(list("People").getByText("1")).toHaveClass("count");
    expect(heading("Waiting for approval")).not.toBeInTheDocument();
    expect(heading("Blocked")).not.toBeInTheDocument();
    expect(screen.queryByText("No one matches")).not.toBeInTheDocument();
  });

  it("says No one matches once, with no list, when none has a match", async () => {
    const none = { ...LISTS, waiting: part([]), people: part([]), blocked: part([]) };
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)], "/api/people?search=zz": [answer(none)] });
    await open("/people");

    await search("Search people", "zz");

    expect(screen.getAllByText("No one matches")).toHaveLength(1);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Search people")).toHaveValue("zz");
  });

  it("doesn't say No one matches while a newer search is awaited", async () => {
    const later = held();
    const none = { ...LISTS, waiting: part([]), people: part([]), blocked: part([]) };
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/people": [answer(LISTS)],
      "/api/people?search=zz": [answer(none)],
      "/api/people?search=zzz": [later.reply],
    });
    await open("/people");
    await search("Search people", "zz");

    await search("Search people", "zzz");
    expect(screen.queryByText("No one matches")).not.toBeInTheDocument();

    await later.release(answer(none));
    expect(screen.getByText("No one matches")).toBeInTheDocument();
  });

  const toggle = (title: string) => screen.getByRole("button", { name: title });
  const TITLES = ["Waiting for approval", "People", "Blocked"];

  it("has all three lists open at first, each collapsed and opened again by its heading", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)] });
    await open("/people");
    for (const title of TITLES) {
      expect(toggle(title)).toHaveAttribute("aria-expanded", "true");
      expect(list(title).getByRole("table")).toBeInTheDocument();
    }

    await press("People");

    // A real button, so Enter and Space press it too.
    expect(toggle("People").tagName).toBe("BUTTON");
    expect(toggle("People")).toHaveAttribute("aria-expanded", "false");
    expect(list("People").queryByRole("table")).not.toBeInTheDocument();
    expect(list("People").getByText("2")).toHaveClass("count");
    expect(list("Blocked").getByRole("table")).toBeInTheDocument();

    await press("People");
    expect(row("People", /asha/)).toBeInTheDocument();
  });

  it("keeps a list collapsed when a person was opened and the page is opened again", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/people": [answer(LISTS)],
      "/api/people/person?username=raj": [answer(raj)],
    });
    await open("/people");
    await press("People");
    await act(async () => screen.getByRole("link", { name: /raj/ }).click());
    await pass();

    await followInMenu("People");

    expect(toggle("People")).toHaveAttribute("aria-expanded", "false");
    expect(list("People").getByText("2")).toHaveClass("count");
    expect(toggle("Blocked")).toHaveAttribute("aria-expanded", "true");
  });

  it("keeps a list collapsed during a search, with the number that matches", async () => {
    const found = { ...LISTS, waiting: part([]), people: part([me]), blocked: part([]) };
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)], "/api/people?search=asha": [answer(found)] });
    await open("/people");
    await press("People");

    await search("Search people", "asha");

    expect(toggle("People")).toHaveAttribute("aria-expanded", "false");
    expect(list("People").getByText("1")).toHaveClass("count");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("says nothing about only you while searching, also not before the answer is there", async () => {
    const later = held();
    const none = { ...LISTS, waiting: part([]), people: part([]), blocked: part([]) };
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/people": [answer(ONLY_ME), later.reply],
      "/api/people?search=asha": [answer(ONLY_ME)],
      "/api/people?search=zz": [answer(none)],
    });
    await open("/people");

    await search("Search people", "asha");
    expect(heading("Only you so far")).not.toBeInTheDocument();
    expect(row("People", /asha/)).toBeInTheDocument();

    await search("Search people", "zz");
    expect(screen.getByText("No one matches")).toBeInTheDocument();

    await search("Search people", "");
    expect(heading("Only you so far")).not.toBeInTheDocument();
    expect(screen.queryByText("No one matches")).not.toBeInTheDocument();

    await later.release(answer(ONLY_ME));
    expect(heading("Only you so far")).toBeInTheDocument();
    expect(screen.getByLabelText("Search people")).toBeInTheDocument();
  });

  const tileOf = (title: string, count: number) => screen.getByRole("button", { name: tile(title, count) });
  const pressTile = async (title: string, count: number) => {
    await act(async () => tileOf(title, count).click());
    await pass();
  };
  // jsdom can't scroll: what the page was moved to is noted instead.
  function moves() {
    const moved = vi.fn();
    Element.prototype.scrollIntoView = function (this: Element, options) {
      moved(this.textContent, options);
    };
    return moved;
  }

  it("has a tile for each list, which keeps its number while I search", async () => {
    const found = { ...LISTS, waiting: part([]), people: part([me]), blocked: part([]) };
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)], "/api/people?search=asha": [answer(found)] });
    await open("/people");

    await search("Search people", "asha");

    expect(tileOf("Waiting for approval", 1)).toBeInTheDocument();
    expect(tileOf("People", 2)).toBeInTheDocument();
    expect(tileOf("Blocked", 1)).toBeInTheDocument();
  });

  it("marks the waiting tile only while someone waits", async () => {
    const nobody = { ...LISTS, everyone: { waiting: 0, people: 2, blocked: 1 } };
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS), answer(nobody)] });
    await open("/people");
    expect(tileOf("Waiting for approval", 1)).toHaveClass("warn");
    expect(tileOf("Blocked", 1)).not.toHaveClass("warn");

    await followInMenu("Usage");
    await followInMenu("People");

    expect(tileOf("Waiting for approval", 0)).not.toHaveClass("warn");
  });

  it("opens a collapsed list from its tile, moves there and puts the focus on its heading", async () => {
    const moved = moves();
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)] });
    await open("/people");
    await press("Blocked");

    await pressTile("Blocked", 1);

    expect(toggle("Blocked")).toHaveAttribute("aria-expanded", "true");
    expect(toggle("Blocked")).toHaveFocus();
    expect(moved).toHaveBeenCalledExactlyOnceWith("Blocked1", { behavior: "smooth" });

    // Again, also for a list that's open.
    await pressTile("Blocked", 1);
    expect(moved).toHaveBeenCalledTimes(2);
  });

  it("moves at once for someone who turned animations off", async () => {
    const moved = moves();
    window.matchMedia = vi.fn((query: string) => ({ matches: query.includes("reduced-motion") }) as MediaQueryList);
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)] });
    await open("/people");

    await pressTile("People", 2);

    expect(moved).toHaveBeenCalledExactlyOnceWith("People2", { behavior: "auto" });
    delete (window as Partial<Window>).matchMedia;
  });

  it("empties a search that hides the tile's list, and moves once the list is there", async () => {
    const moved = moves();
    const later = held();
    const found = { ...LISTS, waiting: part([]), people: part([me]), blocked: part([]) };
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/people": [answer(LISTS), later.reply],
      "/api/people?search=asha": [answer(found)],
    });
    await open("/people");
    await press("Blocked");
    await search("Search people", "asha");

    await pressTile("Blocked", 1);

    expect(screen.getByLabelText("Search people")).toHaveValue("");
    expect(moved).not.toHaveBeenCalled();

    await later.release(answer(LISTS));

    expect(toggle("Blocked")).toHaveAttribute("aria-expanded", "true");
    expect(toggle("Blocked")).toHaveFocus();
    expect(moved).toHaveBeenCalledExactlyOnceWith("Blocked1", { behavior: "smooth" });
  });

  it("keeps a search that has a match in the tile's list", async () => {
    const moved = moves();
    const found = { ...LISTS, waiting: part([]), people: part([me]), blocked: part([]) };
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)], "/api/people?search=asha": [answer(found)] });
    await open("/people");
    await search("Search people", "asha");

    await pressTile("People", 2);

    expect(screen.getByLabelText("Search people")).toHaveValue("asha");
    expect(moved).toHaveBeenCalledExactlyOnceWith("People1", { behavior: "smooth" });
  });

  it("adds the next rows to the one list that Load more was pressed under", async () => {
    const first = { ...LISTS, people: part([person("ann"), person("bo")], 3, true) };
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/people?search=example": [answer(first)],
      "/api/people": [answer(LISTS)],
      "/api/people/more?list=people&after=bo&search=example": [answer(part([person("cy")], 3))],
    });
    await open("/people");
    await search("Search people", "example");

    await press("Load more");

    expect(list("People").getAllByRole("link").map((link) => link.textContent)).toEqual([
      "annann@example.com", "bobo@example.com", "cycy@example.com",
    ].map((text) => expect.stringContaining(text)));
    expect(list("Blocked").getAllByRole("link")).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("doesn't ask for more twice when the list was collapsed and opened again while Load more waits", async () => {
    const next = held();
    const more = "/api/people/more?list=people&after=bo";
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/people": [answer({ ...LISTS, people: part([person("ann"), person("bo")], 3, true) })],
      [more]: [next.reply],
    });
    await open("/people");
    await press("Load more");

    await press("People");
    // Closed, neither the rows nor the button can be reached.
    expect(list("People").queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(list("People").queryByRole("link")).not.toBeInTheDocument();
    await press("People");
    await press("Load more");

    expect(callsTo(fetch, more)).toHaveLength(1);
    await next.release(answer(part([person("cy")], 3)));
    expect(list("People").getAllByRole("link")).toHaveLength(3);
  });

  it("shows no one twice when someone shown was blocked again meanwhile, and goes on from the end", async () => {
    const blocked = (username: string) => ({
      username, email: `${username}@example.com`, blocked_by: "asha", blocked_at: "2026-12-19T08:00:00Z",
    });
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/people": [answer({ ...LISTS, blocked: part([blocked("ann"), blocked("bo")], 3, true) })],
      // "bo" is the newest block now, so what's behind them starts at the top again.
      "/api/people/more?list=blocked&after=bo": [answer(part([blocked("ann")], 3, true))],
      "/api/people/more?list=blocked&after=ann": [answer(part([blocked("cy")], 3))],
    });
    await open("/people");

    await press("Load more");
    await press("Load more");

    expect(list("Blocked").getAllByRole("link")).toHaveLength(3);
    expect(fetch).toHaveBeenCalledWith("/api/people/more?list=blocked&after=ann", expect.anything());
  });
});
