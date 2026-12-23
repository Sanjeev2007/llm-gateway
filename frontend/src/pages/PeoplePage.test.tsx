import { act, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { formatWhen } from "../shared/formatWhen";
import { answer, follow, gateway, heading, open, press, unreachable } from "../test-gateway";

const ADMIN = { username: "asha", role: "admin", status: "approved", company_name: "Veridian Insights" };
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
      `rajraj@example.comwaiting${formatWhen("2026-12-20T09:10:00Z")}`
    );
    expect(row("People", /asha/)).toHaveTextContent("asha@example.comapprovedAdmin");
    expect(row("People", /old\.sam/)).toHaveTextContent("sam@example.comremovedViewer");
    expect(row("People", /old\.sam/)).toHaveClass("removed");
    expect(row("Blocked", /eve/)).toHaveTextContent(
      `eve@example.comblockedasha${formatWhen("2026-12-19T08:00:00Z")}`
    );
  });

  const raj = { username: "raj", email: "raj@example.com", role: "viewer", status: "waiting" };

  it.each([
    ["the row", () => screen.getByText("waiting").click()],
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

    expect(heading("raj waiting")).toBeInTheDocument();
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

  it("goes back to the lists from the sidebar", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [answer(LISTS)] });
    await open("/usage");

    await follow("People");

    expect(heading("Waiting for approval")).toBeInTheDocument();
  });
});
