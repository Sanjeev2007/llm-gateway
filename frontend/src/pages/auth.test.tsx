import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

const WAITING = { username: "raj", role: "viewer", status: "waiting", company_name: "Veridian Insights" };
const APPROVED = { ...WAITING, status: "approved" };

function refused(status: number, type: string, message: string) {
  return () => Response.json({ error: { type, message } }, { status });
}
const answer = (body: object) => () => Response.json(body);
const unreachable = () => Promise.reject(new TypeError("Failed to fetch"));
const notLoggedIn = refused(401, "not_logged_in", "You're not logged in");
const loggedOut = refused(401, "logged_out", "You've been logged out");

type Reply = () => Response | Promise<Response>;

// Stand-in gateway: each address answers with its replies in turn, then repeats the last one.
function gateway(replies: Record<string, Reply[]>) {
  const all: Record<string, Reply[]> = {
    "/health": [answer({ status: "ok", company_name: "Veridian Insights", database: "ok" })],
    ...replies,
  };
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (path) => {
    const queue = all[String(path)];
    return (queue.length > 1 ? queue.shift()! : queue[0])();
  });
}

const callsTo = (fetch: ReturnType<typeof gateway>, path: string) =>
  fetch.mock.calls.filter(([to]) => to === path);

function held() {
  let release: (response: Response) => void = () => {};
  const promise = new Promise<Response>((resolve) => (release = resolve));
  return { reply: () => promise, release: (reply: () => Response) => act(async () => release(reply())) };
}

// Lets answers arrive, and moves the clock on for the Waiting screen's checks.
const pass = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));

async function open(path = "/") {
  window.history.pushState({}, "", path);
  const view = render(<App />);
  await pass();
  return view;
}

function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label, { selector: "input" }), { target: { value } });
}

async function press(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
  await pass();
}

async function follow(name: string) {
  fireEvent.click(screen.getByRole("link", { name }));
  await pass();
}

const heading = (name: string) => screen.queryByRole("heading", { name });
const dashboard = () => screen.queryByText("Veridian Insights · gateway ok");

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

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
      "/api/logout": [() => new Response(null, { status: 204 })],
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
