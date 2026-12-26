import { act, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  answer,
  callsTo,
  dashboard,
  done,
  fakeTimersForEachTest,
  follow,
  gateway,
  heading,
  loggedOut,
  messageAt,
  notLoggedIn,
  open,
  pass,
  press,
  refused,
  type,
  unreachable,
  VIEWER,
} from "../test-gateway";

const FORGOT = "/api/forgot-password";
const SET = "/api/new-password";
const NO_LONGER_WORKS = "This link no longer works. Ask for a new one.";

fakeTimersForEachTest();

const sentTo = (fetch: ReturnType<typeof gateway>, path: string) =>
  callsTo(fetch, path).map(([, sent]) => JSON.parse(String(sent?.body)));

describe("Forgot password", () => {
  it("asks for the email from Login, and says the same whoever it is", async () => {
    const fetch = gateway({ "/api/me": [notLoggedIn], [FORGOT]: [done] });
    await open();

    await follow("Forgot password?");
    type("Email", "raj@example.test");
    await press("Send link");

    expect(sentTo(fetch, FORGOT)).toEqual([{ email: "raj@example.test" }]);
    expect(screen.getByRole("status")).toHaveTextContent("If this email has an account, a link is on its way.");
    await follow("Log in");
    expect(heading("Log in")).toBeInTheDocument();
  });

  it("says what's wrong with the email, and shows a refusal", async () => {
    gateway({ [FORGOT]: [refused(400, "bad_request", "email needed")] });
    await open("/forgot-password");

    type("Email", "raj");
    await pass(1000);
    expect(messageAt("Email")).toBe("must look like name@company.com");
    await press("Send link");

    expect(screen.getByRole("alert")).toHaveTextContent("email needed");
    expect(screen.queryByText(/on its way/)).not.toBeInTheDocument();
  });
});

describe("The link in the email", () => {
  it("sets a new password, and then leads to Login", async () => {
    const fetch = gateway({ "/api/me": [notLoggedIn], [SET]: [done], "/api/logout": [done] });
    await open("/new-password#3.99.abc");

    type("Password", "battery staple");
    await press("Save password");

    expect(sentTo(fetch, SET)).toEqual([{ token: "3.99.abc", password: "battery staple" }]);
    expect(heading("New password saved")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Log in" })).toHaveFocus();
    await press("Log in");
    expect(heading("Log in")).toBeInTheDocument();
  });

  it("takes the secret out of the address at once, and leaves no way back to it", async () => {
    gateway({});
    const before = window.history.length;
    await open("/new-password#3.99.abc");

    expect(window.location.pathname + window.location.hash).toBe("/new-password");
    expect(window.history.length).toBe(before + 1); // only the opening itself
  });

  it("opens while someone else is logged in here, and logs them out before Login", async () => {
    const fetch = gateway({ "/api/me": [answer(VIEWER), notLoggedIn], [SET]: [done], "/api/logout": [done] });
    const dashboardTab = await open();
    expect(dashboard()).toBeInTheDocument();
    dashboardTab.unmount();
    await open("/new-password#3.99.abc");

    type("Password", "battery staple");
    await press("Save password");
    expect(callsTo(fetch, "/api/logout")).toHaveLength(0);
    await press("Log in");

    expect(callsTo(fetch, "/api/logout")).toHaveLength(1);
    expect(heading("Log in")).toBeInTheDocument();
  });

  it("says that a used or old link no longer works, and leads to a new one", async () => {
    gateway({ [SET]: [refused(409, "out_of_date", NO_LONGER_WORKS)] });
    await open("/new-password#3.99.abc");

    type("Password", "battery staple");
    await press("Save password");
    expect(screen.getByRole("alert")).toHaveTextContent(NO_LONGER_WORKS);
    await follow("Ask for a new link");

    expect(heading("Forgot password")).toBeInTheDocument();
  });

  it("starts afresh with another link opened in the same tab", async () => {
    const fetch = gateway({ [SET]: [refused(409, "out_of_date", NO_LONGER_WORKS), done] });
    await open("/new-password#3.99.old");
    type("Password", "battery staple");
    await press("Save password");

    await act(async () => {
      window.location.hash = "#3.99.new";
    });
    await pass(10);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    type("Password", "battery staple");
    await press("Save password");

    expect(sentTo(fetch, SET).map((sent) => sent.token)).toEqual(["3.99.old", "3.99.new"]);
    expect(heading("New password saved")).toBeInTheDocument();
  });

  it("without its secret, as after a reload, asks to open the email again", async () => {
    gateway({});
    await open("/new-password");

    expect(screen.getByText("Open the link in your email again, or ask for a new one.")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("says a second after typing that a password is too short", async () => {
    gateway({});
    await open("/new-password#3.99.abc");

    type("Password", "seven77");
    await pass(1000);

    expect(messageAt("Password")).toBe("must be at least 8 characters");
  });

  it("stays and says so when logging out can't reach the gateway", async () => {
    gateway({ "/api/me": [loggedOut], [SET]: [done], "/api/logout": [unreachable] });
    await open("/new-password#3.99.abc");
    type("Password", "battery staple");
    await press("Save password");

    await press("Log in");

    expect(screen.getByRole("alert")).toHaveTextContent("Can't reach the gateway");
    expect(heading("New password saved")).toBeInTheDocument();
  });
});
