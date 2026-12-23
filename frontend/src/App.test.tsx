import { toast } from "@ui-sdk/react/toast";
import { act, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  dashboard,
  done,
  follow,
  gateway,
  heading,
  held,
  loggedOut,
  open,
  pass,
  press,
  type,
  unreachable,
  notLoggedIn,
  refused,
} from "./test-gateway";
import { approvePerson, getPeople } from "./api";

// What the Usage page loads when there are no requests yet.
const NO_USAGE = answer({ price_list: "real", total: {}, apps: [] });

const menuLink = (name: string) =>
  within(screen.getByRole("navigation", { name: "Pages" })).queryByRole("link", { name });

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  act(() => toast.dismiss());
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("opening the dashboard", () => {
  it("opens an approved person's Live map, asking who they are once", async () => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)] });

    await open();
    await pass(10_000);

    expect(dashboard()).toBeInTheDocument();
    expect(callsTo(fetch, "/api/me")).toHaveLength(1);
  });

  it("says it can't reach the gateway, and Try again loads the page", async () => {
    gateway({ "/api/me": [unreachable, answer(ADMIN)] });

    await open();
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    expect(
      screen.getByText(
        "The dashboard couldn't load this page. Requests from apps may still be working. Check that the gateway is running, then try again."
      )
    ).toBeInTheDocument();
    await press("Try again");

    expect(dashboard()).toBeInTheDocument();
    expect(heading("Can't reach the gateway")).not.toBeInTheDocument();
  });

  it("lands on the Live map after logging in again from another page", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/logout": [done], "/api/login": [answer(ADMIN)] });
    await open("/usage");

    await press("Log out");
    type("Username", "asha");
    type("Password", "test-password");
    await press("Log in");

    expect(dashboard()).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
  });
});

describe("a page change inside the dashboard", () => {
  it("asks who's logged in again, with the new page on screen meanwhile", async () => {
    const check = held();
    const fetch = gateway({ "/api/me": [answer(ADMIN), check.reply] });
    await open();

    await follow("Usage");

    expect(callsTo(fetch, "/api/me")).toHaveLength(2);
    expect(heading("Usage")).toBeInTheDocument();
    expect(screen.queryByText("Loading…")).not.toBeInTheDocument();
  });

  it("sends a login the gateway ended to Login, saying so", async () => {
    gateway({ "/api/me": [answer(ADMIN), loggedOut] });
    await open();

    await follow("Usage");

    expect(heading("Log in")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("You've been logged out");
    expect(window.location.pathname).toBe("/");
  });

  it("shows the error in place of the page when the gateway can't be reached, until Try again works", async () => {
    const check = held();
    const fetch = gateway({ "/api/me": [answer(ADMIN), unreachable, check.reply], "/api/usage": [NO_USAGE] });
    await open();

    await follow("Usage");
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    expect(heading("Usage")).not.toBeInTheDocument();
    expect(menuLink("Apps")).toBeInTheDocument();
    await press("Try again");
    await press("Try again");
    expect(callsTo(fetch, "/api/me")).toHaveLength(3);
    await check.release(answer(ADMIN));
    await pass();

    expect(heading("Usage")).toBeInTheDocument();
    expect(heading("Can't reach the gateway")).not.toBeInTheDocument();
  });

  it("takes Audit away from an admin who is now a viewer", async () => {
    gateway({ "/api/me": [answer(ADMIN), answer(VIEWER)] });
    await open();

    await follow("Audit");

    expect(heading("Only admins can see the audit")).toBeInTheDocument();
    expect(menuLink("Audit")).not.toBeInTheDocument();
  });

  it.each([
    ["admin", answer(ADMIN)],
    ["logged out", loggedOut],
    ["unreachable", () => new Response("not the gateway", { status: 502 })],
  ])("ignores an older '%s' answer that arrives after a newer one", async (_, older) => {
    const first = held();
    gateway({ "/api/me": [answer(ADMIN), first.reply, answer(VIEWER)] });
    await open();

    await follow("Usage");
    await follow("Apps");
    await first.release(older);
    await pass();

    expect(heading("Apps")).toBeInTheDocument();
    expect(menuLink("Audit")).not.toBeInTheDocument();
  });
});

describe("Log out from the sidebar", () => {
  it("goes to Login", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/logout": [done] });
    await open("/apps");

    await press("Log out");

    expect(heading("Log in")).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
  });

  it("stays, and says so in a pop-up, when the gateway can't be reached", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/logout": [unreachable] });
    await open();

    await press("Log out");
    await pass(50);

    expect(dashboard()).toBeInTheDocument();
    expect(document.querySelector('[data-slot="toast"]')).toHaveTextContent("Can't reach the gateway");
  });

  it("isn't undone by a page check that answers afterwards", async () => {
    const check = held();
    gateway({ "/api/me": [answer(ADMIN), check.reply], "/api/logout": [done] });
    await open();

    await follow("Usage");
    await press("Log out");
    await check.release(answer(ADMIN));
    await pass();

    expect(heading("Log in")).toBeInTheDocument();
  });
});

describe("the test page", () => {
  it("still works at /test-page, with its pop-up messages", async () => {
    const fetch = gateway({});
    await open("/test-page");

    await press("Show a message");
    await pass(50);

    expect(document.querySelector('[data-slot="toast"]')).toHaveTextContent("Message 1");
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("a call inside the dashboard that finds the login ended", () => {
  const CALLS = [
    ["a page's loading", "/api/people", getPeople],
    ["an action", "/api/people/approve", () => approvePerson("raj")],
  ] as const;

  it.each(CALLS)("shows Login and why, and %s never hears of it", async (_, address, call) => {
    gateway({ "/api/me": [answer(ADMIN)], [address]: [loggedOut], "/api/usage": [NO_USAGE] });
    await open("/usage"); // a page that doesn't make this call itself
    const heard = vi.fn();

    act(() => void call().then(heard, heard));
    await pass();

    expect(screen.getByText("You've been logged out")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Log in" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
    expect(heard).not.toHaveBeenCalled();
  });

  it("shows Login without a message when there is no login at all", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/people": [notLoggedIn], "/api/usage": [NO_USAGE] });
    await open("/usage"); // a page that doesn't make this call itself

    act(() => void getPeople());
    await pass();

    expect(screen.getByRole("button", { name: "Log in" })).toBeInTheDocument();
    expect(screen.queryByText("You've been logged out")).not.toBeInTheDocument();
  });

  it("shows no pop-up over Login when it was Log out", async () => {
    gateway({ "/api/me": [answer(ADMIN)], "/api/logout": [loggedOut] });
    await open();

    await press("Log out");

    expect(screen.getByRole("button", { name: "Log in" })).toBeInTheDocument();
    expect(document.querySelector('[data-slot="toast"]')).not.toBeInTheDocument();
  });

  it("leaves wrong details on the Login form", async () => {
    const wrong = refused(401, "wrong_details", "wrong username or password");
    gateway({ "/api/me": [notLoggedIn], "/api/login": [wrong] });
    await open();

    type("Username", "asha");
    type("Password", "test-password");
    await press("Log in");

    expect(screen.getByText("wrong username or password")).toBeInTheDocument();
  });
});
