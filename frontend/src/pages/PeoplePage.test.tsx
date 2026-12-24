import { act, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { formatWhen } from "../shared/formatWhen";
import { ADMIN, VIEWER, answer, follow, gateway, heading, held, open, press, refused, unreachable } from "../test-gateway";

const me = { username: "asha", email: "asha@example.com", role: "admin", status: "approved" };
const LISTS = {
  waiting: [{ username: "raj", email: "raj@example.com", signed_up_at: "2026-12-20T09:10:00Z" }],
  people: [me, { username: "old.sam", email: "sam@example.com", role: "viewer", status: "removed" }],
  blocked: [{ username: "eve", email: "eve@example.com", blocked_by: "asha", blocked_at: "2026-12-19T08:00:00Z" }],
};

const list = (title: string) => within(screen.getByRole("heading", { name: title, level: 2 }).closest(".card") as HTMLElement);
const row = (title: string, name: RegExp) => list(title).getByRole("link", { name }).closest("tr")!;

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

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
    expect(row("Blocked", /eve/)).toHaveTextContent(
      `eve@example.comBlockedasha${formatWhen("2026-12-19T08:00:00Z")}`
    );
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
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer({ waiting: [], people: [me], blocked: [] })] });

    await open("/people");

    expect(heading("Only you so far")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Invite/ })).not.toBeInTheDocument();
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
    expect(fetch.mock.calls.map(([path]) => path)).toEqual(["/api/me"]);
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
});
