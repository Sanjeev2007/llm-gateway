import { screen } from "@testing-library/react";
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
  held,
  loggedOut,
  messageAt,
  notLoggedIn,
  open,
  pass,
  press,
  refused,
  type,
  unreachable,
} from "../test-gateway";

const WAITING = { username: "raj", role: "viewer", status: "waiting", company_name: "Veridian Insights" };
const APPROVED = { ...WAITING, status: "approved" };

fakeTimersForEachTest();

describe("opening the dashboard", () => {
  it("lands on Login, with no message, at any address when not logged in", async () => {
    gateway({ "/api/me": [notLoggedIn] });

    await open("/people");

    expect(heading("Log in")).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("shows Login, not the Sign up form, at /signup when not logged in", async () => {
    gateway({ "/api/me": [notLoggedIn] });

    await open("/signup");

    expect(heading("Log in")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
  });

  it("says you've been logged out when the gateway ended the login", async () => {
    gateway({ "/api/me": [loggedOut] });

    await open();

    expect(screen.getByRole("status")).toHaveTextContent("You've been logged out");
  });

  it("offers Try again when the gateway can't be reached", async () => {
    gateway({ "/api/me": [unreachable, answer(APPROVED)] });

    await open();
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    await press("Try again");

    expect(dashboard()).toBeInTheDocument();
  });
});

describe("Login", () => {
  it("logs in with the typed details and opens the dashboard", async () => {
    const fetch = gateway({ "/api/me": [notLoggedIn, answer(APPROVED)], "/api/login": [answer(APPROVED)] });
    await open();

    type("Username", "raj");
    type("Password", "test-password");
    await press("Log in");

    expect(dashboard()).toBeInTheDocument();
    const [, sent] = callsTo(fetch, "/api/login")[0];
    expect(JSON.parse(String(sent?.body))).toEqual({ username: "raj", password: "test-password" });
  });

  it.each([
    ["wrong_details", "wrong username or password"],
    ["too_many_tries", "Too many tries. Try again in 15 minutes."],
    ["waiting", "Your account is still waiting for approval"],
  ])("shows the %s refusal and keeps what was typed", async (errorType, message) => {
    gateway({ "/api/me": [loggedOut], "/api/login": [refused(403, errorType, message)] });
    await open();

    type("Username", "raj");
    type("Password", "test-password");
    await press("Log in");

    expect(screen.getByRole("alert")).toHaveTextContent(message);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Username")).toHaveValue("raj");
    expect(screen.getByLabelText("Password", { selector: "input" })).toHaveValue("test-password");
  });

  it("can't be pressed twice while waiting for the answer", async () => {
    const login = held();
    const fetch = gateway({ "/api/me": [notLoggedIn], "/api/login": [login.reply] });
    await open();

    await press("Log in");
    await press("Log in");

    expect(screen.getByRole("button", { name: "Log in" })).toBeDisabled();
    expect(callsTo(fetch, "/api/login")).toHaveLength(1);
  });

  it("lets the person in when the answer arrives after moving to Sign up", async () => {
    const login = held();
    gateway({ "/api/me": [notLoggedIn, answer(APPROVED)], "/api/login": [login.reply] });
    await open();

    await press("Log in");
    await follow("Sign up");
    await login.release(answer(APPROVED));
    await pass();

    expect(dashboard()).toBeInTheDocument();
  });
});

describe("Login's boxes while typing", () => {
  it("say only that they're empty, a second after typing stops, and send nothing", async () => {
    const fetch = gateway({ "/api/me": [notLoggedIn] });
    await open();

    type("Username", "r");
    type("Username", "");
    await pass(999);
    expect(messageAt("Username")).toBeUndefined();
    await pass(1);
    expect(messageAt("Username")).toBe("username needed");
    expect(screen.getByLabelText("Username")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Username")).toHaveAccessibleDescription("username needed");
    expect(messageAt("Password")).toBeUndefined();

    type("Username", "r");
    expect(messageAt("Username")).toBeUndefined();
    // Sign-up's rule for a password isn't Login's to tell.
    type("Password", "short");
    await pass(1000);

    expect(messageAt("Password")).toBeUndefined();
    type("Password", "");
    await pass(1000);
    expect(messageAt("Password")).toBe("password needed");
    expect(fetch).toHaveBeenCalledOnce(); // only "who am I"
  });
});

describe("Sign up's boxes while typing", () => {
  it.each([
    ["Username", "  ", "username needed"],
    ["Username", "a".repeat(255), "must be at most 254 characters"],
    ["Password", "seven77", "must be at least 8 characters"],
    ["Email", "abc", "must look like name@company.com"],
  ])("say after a second what's wrong with %s %j, until it's typed in again", async (label, typed, message) => {
    gateway({ "/api/me": [notLoggedIn] });
    await open();
    await follow("Sign up");

    type(label, typed);
    await pass(999);
    expect(messageAt(label)).toBeUndefined();
    await pass(1);
    expect(messageAt(label)).toBe(message);
    expect(screen.getByLabelText(label, { selector: "input" })).toHaveAttribute("aria-invalid", "true");
    expect(screen.getAllByRole("textbox").filter((box) => box.getAttribute("aria-invalid") === "true").length).toBeLessThan(2);

    type(label, "raj@example.test");
    expect(messageAt(label)).toBeUndefined();
    await pass(1000);
    expect(messageAt(label)).toBeUndefined();
  });
});

describe("Sign up asks whether a username or an email is taken", () => {
  const CHECK = "/api/sign-up/check";
  const BOXES = [
    ["Username", "raj", { username: "raj" }],
    ["Email", "raj@example.test", { email: "raj@example.test" }],
  ] as const;

  async function openSignUp(replies: Parameters<typeof gateway>[0] = {}) {
    const fetch = gateway({ "/api/me": [notLoggedIn], ...replies });
    await open();
    await follow("Sign up");
    return fetch;
  }

  it.each(BOXES)("%s: says so under its box a second after typing stops", async (label, typed, sent) => {
    const fetch = await openSignUp({ [CHECK]: [answer({ problem: "already taken" })] });

    type(label, ` ${typed} `);
    await pass(999);
    expect(callsTo(fetch, CHECK)).toHaveLength(0);
    expect(messageAt(label)).toBeUndefined();
    await pass(1);

    expect(messageAt(label)).toBe("already taken");
    expect(JSON.parse(String(callsTo(fetch, CHECK)[0][1]?.body))).toEqual(sent);
    type(label, `x${typed}`);
    expect(messageAt(label)).toBeUndefined();
  });

  it.each(BOXES)("%s: ignores an answer about an earlier text", async (label, typed) => {
    const first = held();
    await openSignUp({ [CHECK]: [first.reply, answer({ problem: null })] });

    type(label, typed);
    await pass(1000);
    type(label, `x${typed}`);
    await pass(1000);
    await first.release(answer({ problem: "already taken" }));

    expect(messageAt(label)).toBeUndefined();
  });

  it.each(BOXES)("%s: stays quiet when the gateway can't be asked", async (label, typed) => {
    const fetch = await openSignUp({ [CHECK]: [unreachable] });

    type(label, typed);
    await pass(1000);

    expect(callsTo(fetch, CHECK)).toHaveLength(1);
    expect(messageAt(label)).toBeUndefined();
  });

  it("can still be sent after asking too often", async () => {
    const fetch = await openSignUp({
      [CHECK]: [refused(429, "too_many_tries", "Too many tries. Try again in 1 minute.")],
      "/api/sign-up": [answer(APPROVED)],
    });

    type("Username", "raj");
    await pass(1000);
    expect(messageAt("Username")).toBeUndefined();
    await press("Sign up");

    expect(callsTo(fetch, "/api/sign-up")).toHaveLength(1);
  });

  it("asks nothing about an empty or misshapen value", async () => {
    const fetch = await openSignUp();

    type("Username", "  ");
    type("Email", "raj");
    await pass(1000);

    expect(callsTo(fetch, CHECK)).toHaveLength(0);
  });

  it("drops an answer that comes while the form is being sent", async () => {
    const signingUp = held();
    await openSignUp({ "/api/sign-up": [signingUp.reply], [CHECK]: [answer({ problem: "already taken" })] });

    type("Username", "raj");
    await press("Sign up");
    await pass(1000);

    expect(messageAt("Username")).toBeUndefined();
  });

  it("isn't done on Login", async () => {
    const fetch = gateway({ "/api/me": [notLoggedIn] });
    await open();

    type("Username", "raj");
    await pass(1000);

    expect(fetch).toHaveBeenCalledOnce(); // only "who am I"
  });
});

describe("Sign up", () => {
  // Logged out, Sign up is only reached through the link on Login.
  async function openSignUp() {
    await open();
    await follow("Sign up");
  }

  async function signUpAs(username: string) {
    type("Username", username);
    type("Password", "test-password");
    type("Email", `${username}@example.test`);
    await press("Sign up");
  }

  it("links to Log in and back", async () => {
    gateway({ "/api/me": [notLoggedIn] });
    await open();

    await follow("Sign up");
    expect(screen.getByText("Already have an account?", { exact: false })).toBeInTheDocument();
    await follow("Log in");

    expect(heading("Log in")).toBeInTheDocument();
  });

  it("takes the first person straight in", async () => {
    const fetch = gateway({ "/api/me": [notLoggedIn, answer(APPROVED)], "/api/sign-up": [answer(APPROVED)] });
    await openSignUp();

    await signUpAs("raj");

    expect(dashboard()).toBeInTheDocument();
    const [, sent] = callsTo(fetch, "/api/sign-up")[0];
    expect(JSON.parse(String(sent?.body))).toEqual({
      username: "raj",
      password: "test-password",
      email: "raj@example.test",
    });
  });

  it("shows the second person the Waiting screen", async () => {
    gateway({ "/api/me": [notLoggedIn, answer(WAITING)], "/api/sign-up": [answer(WAITING)] });
    await openSignUp();

    await signUpAs("raj");

    expect(heading("Waiting for approval")).toBeInTheDocument();
    expect(screen.getByText("You've signed up as raj.", { exact: false })).toBeInTheDocument();
    expect(dashboard()).not.toBeInTheDocument();
  });

  it.each([
    ["already_taken", "already taken"],
    ["blocked", "This username or email is blocked"],
    ["bad_request", "The password needs at least 8 characters"],
  ])("shows the gateway's %s message", async (errorType, message) => {
    gateway({ "/api/me": [notLoggedIn], "/api/sign-up": [refused(400, errorType, message)] });
    await openSignUp();

    await signUpAs("raj");

    expect(screen.getByRole("alert")).toHaveTextContent(message);
    expect(screen.getByLabelText("Email")).toHaveValue("raj@example.test");
  });
});

describe("Waiting screen", () => {
  it("is all a waiting person sees, whatever address they type", async () => {
    gateway({ "/api/me": [answer(WAITING)] });

    await open("/signup");

    expect(heading("Waiting for approval")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("opens the dashboard once approved, checking again after failures", async () => {
    gateway({ "/api/me": [answer(WAITING), answer(WAITING), unreachable, answer(APPROVED)] });
    await open();

    await pass(3000);
    await pass(3000);
    expect(heading("Waiting for approval")).toBeInTheDocument();
    await pass(3000);

    expect(dashboard()).toBeInTheDocument();
  });

  it("goes to Login with the logged-out line when rejected", async () => {
    gateway({ "/api/me": [answer(WAITING), loggedOut] });
    await open();

    await pass(3000);

    expect(screen.getByRole("status")).toHaveTextContent("You've been logged out");
  });

  it("goes to Login, not Sign up, when rejected while at /signup", async () => {
    gateway({ "/api/me": [answer(WAITING), loggedOut] });
    await open("/signup");

    await pass(3000);

    expect(heading("Log in")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("You've been logged out");
  });

  it("waits for one check to answer before starting the next", async () => {
    const check = held();
    const fetch = gateway({ "/api/me": [answer(WAITING), check.reply] });
    await open();

    await pass(10_000);

    expect(callsTo(fetch, "/api/me")).toHaveLength(2);
  });

  it("stops checking when the screen closes", async () => {
    const check = held();
    const fetch = gateway({ "/api/me": [answer(WAITING), check.reply] });
    const view = await open();
    await pass(3000);

    view.unmount();
    await check.release(answer(WAITING));
    await pass(10_000);

    expect(callsTo(fetch, "/api/me")).toHaveLength(2);
  });

  it("logs out to Login and stops checking", async () => {
    const fetch = gateway({
      "/api/me": [answer(WAITING)],
      "/api/logout": [done],
    });
    await open();

    await press("Log out");
    await pass(10_000);

    expect(heading("Log in")).toBeInTheDocument();
    expect(callsTo(fetch, "/api/me")).toHaveLength(1);
  });

  it("stays and says so when Log out can't reach the gateway", async () => {
    gateway({ "/api/me": [answer(WAITING)], "/api/logout": [unreachable] });
    await open();

    await press("Log out");

    expect(screen.getByRole("alert")).toHaveTextContent("Can't reach the gateway");
    expect(heading("Waiting for approval")).toBeInTheDocument();
  });
});
