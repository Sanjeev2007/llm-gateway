import { act, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  follow,
  gateway,
  heading,
  loggedOut,
  open,
  pass,
  press,
  unreachable,
} from "../test-gateway";

const WAITING = "/api/people/waiting";
const waiting = (count: number) => answer({ waiting: count });
const people = () => within(screen.getByRole("navigation", { name: "Pages" })).getByRole("link", { name: /^People/ });

// The test's browser puts a space between the parts of a name, where a real one may not.
const named = (count: number) => new RegExp(`^People ?, ${count} waiting for approval$`);

async function showTab(hidden: boolean) {
  vi.spyOn(document, "hidden", "get").mockReturnValue(hidden);
  await act(async () => void document.dispatchEvent(new Event("visibilitychange")));
  await pass();
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("the number of waiting people in the menu", () => {
  it("shows when the dashboard opens, says what it means, and is asked for every 30 seconds", async () => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [WAITING]: [waiting(2), waiting(3), waiting(0)] });

    await open();
    expect(people()).toHaveAccessibleName(named(2));
    expect(people().querySelector(".count")).toHaveTextContent("2");

    await pass(29_000);
    expect(callsTo(fetch, WAITING)).toHaveLength(1);
    await pass(1000);
    expect(people()).toHaveAccessibleName(named(3));

    await pass(30_000);
    expect(people()).toHaveAccessibleName("People");
    expect(people().querySelector(".count")).not.toBeInTheDocument();
  });

  it("is asked for again after an approval", async () => {
    const raj = { username: "raj", email: "raj@example.com", role: "viewer", status: "waiting", recent_changes: [] };
    gateway({
      "/api/me": [answer(ADMIN)],
      [WAITING]: [waiting(1), waiting(0)],
      "/api/people/person?username=raj": [answer(raj), answer({ ...raj, status: "approved" })],
      "/api/people/approve": [answer({ ...raj, status: "approved" })],
    });
    await open("/people/person?username=raj");
    expect(people()).toHaveAccessibleName(named(1));

    await press("Approve as Viewer");

    expect(people()).toHaveAccessibleName("People");
  });

  it("is asked for when a background tab is shown again, not when it's left", async () => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [WAITING]: [waiting(1), waiting(4)] });
    await open();

    await showTab(true);
    expect(callsTo(fetch, WAITING)).toHaveLength(1);
    await showTab(false);

    expect(people()).toHaveAccessibleName(named(4));
  });

  it("stays as it was, without a word, when asking fails", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [WAITING]: [waiting(2), unreachable] });
    await open();

    await pass(30_000);

    expect(people()).toHaveAccessibleName(named(2));
    expect(screen.queryByText(/reach the gateway/)).not.toBeInTheDocument();
  });

  it("goes to Login when the login has ended, as any call does", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [WAITING]: [waiting(0), loggedOut] });
    await open();

    await pass(30_000);

    expect(screen.getByText("You've been logged out")).toBeInTheDocument();
    expect(heading("Live map")).not.toBeInTheDocument();
  });

  it("is never asked for by a viewer", async () => {
    const fetch = gateway({ "/api/me": [answer(VIEWER)], "/api/usage": [unreachable] });
    await open();

    await pass(60_000);
    await follow("Usage");
    await showTab(false);

    expect(callsTo(fetch, WAITING)).toHaveLength(0);
  });
});
