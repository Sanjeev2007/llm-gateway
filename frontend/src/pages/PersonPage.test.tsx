import { toast } from "@ui-sdk/react/toast";
import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { formatWhen } from "../shared/formatWhen";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  confirmWith,
  done,
  follow,
  gateway,
  heading,
  held,
  loggedOut,
  open,
  pass,
  popUps,
  press,
  refused,
  type,
  unreachable,
  whereAmI,
  messageAt,
} from "../test-gateway";

const RAJ = "/api/people/person?username=raj";
const PAGE = "/people/person?username=raj";
const person = (status: string, role = "viewer") => ({ username: "raj", email: "raj@example.com", role, status });
const CHANGE = {
  id: 7,
  when: "2026-12-20T09:10:00Z",
  who: "asha",
  what: "raj's role",
  from: "viewer",
  to: "admin",
};

const buttons = () =>
  [...document.querySelectorAll(".person-actions button")].map((button) => button.textContent);

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  act(() => toast.dismiss());
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("the Person page", () => {
  it.each([
    ["waiting", "viewer", ["Reject and block", "Approve as Viewer"], "—"],
    ["approved", "viewer", ["Remove", "Reset password", "Make Admin"], "Viewer"],
    ["approved", "admin", ["Remove", "Reset password", "Make Viewer"], "Admin"],
    ["removed", "viewer", ["Approve again (as Viewer)"], "Viewer"],
    ["rejected", "viewer", ["Remove from blocked list"], "—"],
  ])("offers what fits someone %s with role %s", async (status, role, offered, shownRole) => {
    gateway({ "/api/me": [answer(ADMIN)], [RAJ]: [answer(person(status, role))] });

    await open(PAGE);

    expect(whereAmI()).toHaveTextContent("People/raj");
    expect(buttons()).toEqual(offered);
    expect(screen.getByText("Role").nextSibling).toHaveTextContent(shownRole);
  });

  it("lists the recent changes, with old and new values", async () => {
    const password = { ...CHANGE, id: 6, what: "Set a new password for raj", from: null, to: null };
    gateway({
      "/api/me": [answer(ADMIN)],
      [RAJ]: [answer({ ...person("approved"), recent_changes: [CHANGE, password] })],
    });

    await open(PAGE);

    expect(heading("Recent changes about raj")).toBeInTheDocument();
    const [, role, reset] = screen.getAllByRole("row");
    expect(role).toHaveTextContent(`${formatWhen(CHANGE.when)}asharaj's role (viewer → admin)`);
    expect(reset).toHaveTextContent(/Set a new password for raj$/);
  });

  it.each(["waiting", "approved", "removed", "rejected"])(
    "gives a viewer no buttons and no recent changes for someone %s",
    async (status) => {
      gateway({ "/api/me": [answer(VIEWER)], [RAJ]: [answer(person(status))] });

      await open(PAGE);

      expect(screen.getByText("Role")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Approve|Reject|Remove|Make|Reset/ })).not.toBeInTheDocument();
      expect(screen.queryByText(/Recent changes/)).not.toBeInTheDocument();
    }
  );

  it("drops the recent changes when the admin stops being one, also when the page can't be loaded again", async () => {
    gateway({
      "/api/me": [answer(ADMIN), answer(VIEWER)],
      [RAJ]: [answer({ ...person("approved", "admin"), recent_changes: [CHANGE] }), unreachable],
      "/api/people/role": [answer(person("approved"))],
    });
    await open(PAGE);
    expect(heading("Recent changes about raj")).toBeInTheDocument();

    await press("Make Viewer");

    expect(heading("Recent changes about raj")).not.toBeInTheDocument();
  });

  it.each([
    ["approved", "Remove", "Remove raj?", "They're logged out at once. Their username and email stay taken.",
      "/api/people/remove", "Removed: logged out at once"],
    ["waiting", "Reject and block", "Reject and block raj?",
      "They can't log in, and their username and email can't be used for another sign-up. An admin can unblock them later.",
      "/api/people/reject", "Rejected and blocked"],
  ])("for someone %s, %s asks first and only Confirm does it", async (status, button, title, text, path, message) => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [RAJ]: [answer(person(status)), answer(person("removed"))],
      [path]: [answer(person("removed"))],
    });
    await open(PAGE);

    await press(button);
    expect(screen.getByRole("alertdialog", { name: title })).toHaveAccessibleDescription(text);
    await confirmWith("Cancel");
    expect(callsTo(fetch, path)).toHaveLength(0);

    await press(button);
    await confirmWith("Confirm");

    expect(callsTo(fetch, path)).toHaveLength(1);
    expect(popUps()).toHaveTextContent(message);
    expect(buttons()).toEqual(["Approve again (as Viewer)"]);
  });

  it("goes to People after removing someone from the blocked list, once confirmed", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [RAJ]: [answer(person("rejected"))],
      "/api/people/unblock": [done],
      "/api/people": [answer({ waiting: [], people: [], blocked: [] })],
    });
    await open(PAGE);

    await press("Remove from blocked list");
    expect(screen.getByRole("alertdialog")).toHaveAccessibleDescription(
      "They go back to waiting, and an admin has to approve them again."
    );
    await confirmWith("Cancel");
    expect(callsTo(fetch, "/api/people/unblock")).toHaveLength(0);

    await press("Remove from blocked list");
    await confirmWith("Confirm");

    expect(window.location.pathname).toBe("/people");
    expect(popUps()).toHaveTextContent("Removed from the blocked list");
  });

  it.each([
    ["waiting", "Approve as Viewer", "/api/people/approve", "Approved as Viewer"],
    ["approved", "Make Admin", "/api/people/role", "raj is now an Admin"],
    ["removed", "Approve again (as Viewer)", "/api/people/bring-back", "Approved again, as a Viewer"],
  ])("for someone %s, %s acts at once, only once while working", async (status, button, path, message) => {
    const slow = held();
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [RAJ]: [answer(person(status)), answer(person("approved", "admin"))],
      [path]: [slow.reply],
    });
    await open(PAGE);

    await press(button);
    await press(button);
    expect(callsTo(fetch, path)).toHaveLength(1);
    await slow.release(answer(person("approved", "admin")));
    await pass();

    expect(popUps()).toHaveTextContent(message);
    expect(buttons()).toContain("Make Viewer");
  });

  it.each([
    ["out_of_date", "raj isn't waiting any more", 2],
    ["not_found", "Nobody has this username", 2],
    ["last_admin", "there must always be at least one admin", 1],
  ])("shows the %s refusal, and loads again only if the page is old", async (errorType, message, loads) => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [RAJ]: [answer(person("waiting")), answer(person("approved"))],
      "/api/people/approve": [refused(409, errorType, message)],
    });
    await open(PAGE);

    await press("Approve as Viewer");

    expect(popUps()).toHaveTextContent(message);
    expect(callsTo(fetch, RAJ)).toHaveLength(loads);
    expect(popUps()).not.toHaveTextContent("Approved as Viewer");
  });

  it.each([
    ["after making themselves a viewer", answer(person("approved")), "raj is now a Viewer"],
    ["after being refused as no longer an admin", refused(403, "not_allowed", "only admins can"), "only admins can"],
  ])("takes the buttons from an admin %s", async (_, reply, message) => {
    gateway({
      "/api/me": [answer(ADMIN), answer(VIEWER)],
      [RAJ]: [answer(person("approved", "admin")), answer(person("approved"))],
      "/api/people/role": [reply],
    });
    await open(PAGE);

    await press("Make Viewer");

    expect(popUps()).toHaveTextContent(message);
    expect(buttons()).toEqual([]);
  });

  it("doesn't come back when the answer arrives after the page was left", async () => {
    const slow = held();
    gateway({ "/api/me": [answer(ADMIN)], [RAJ]: [answer(person("waiting"))], "/api/people/approve": [slow.reply] });
    await open(PAGE);

    await press("Approve as Viewer");
    await follow("Usage");
    await slow.release(answer(person("approved")));
    await pass();

    expect(window.location.pathname).toBe("/usage");
  });

  it("has one title: loading, then the name with its status and email, or that it can't be loaded", async () => {
    const first = held();
    gateway({ "/api/me": [answer(ADMIN)], [RAJ]: [first.reply, answer(person("waiting"))] });
    const titles = () => screen.getAllByRole("heading", { level: 1 }).map((title) => title.textContent);
    await open(PAGE);
    expect(titles()).toEqual(["Person"]);

    await first.release(() => new Response("", { status: 502 }));
    expect(titles()).toEqual(["Can't reach the gateway"]);

    await press("Try again");
    expect(titles()).toEqual(["raj Waiting"]);
    expect(screen.getByTitle("raj@example.com")).toBeInTheDocument();
  });

  it("says when there are no recent changes", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [RAJ]: [answer({ ...person("waiting"), recent_changes: [] })] });

    await open(PAGE);

    expect(screen.getByRole("cell", { name: "No changes yet" })).toBeInTheDocument();
  });

  it("sends an admin who removed themselves to Login", async () => {
    gateway({
      "/api/me": [answer(ADMIN), loggedOut],
      [RAJ]: [answer(person("approved", "admin")), loggedOut],
      "/api/people/remove": [answer(person("removed"))],
    });
    await open(PAGE);

    await press("Remove");
    await confirmWith("Confirm");

    expect(heading("Log in")).toBeInTheDocument();
  });

  it("says nobody has an unknown username, with a way back to People", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [RAJ]: [refused(404, "not_found", "Nobody has this username")],
      "/api/people": [answer({ waiting: [], people: [], blocked: [] })],
    });
    await open(PAGE);

    expect(heading("Person not found")).toBeInTheDocument();
    expect(whereAmI()).toHaveTextContent("People/Not found");
    await follow("Go to People");

    expect(window.location.pathname).toBe("/people");
  });

  it("keeps a username with / and ? whole, from the list to the action", async () => {
    const username = "a/b?c d";
    const odd = { username, email: "odd@example.com", role: "viewer", status: "approved" };
    const path = `/api/people/person?${new URLSearchParams({ username })}`;
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/people": [answer({ waiting: [], people: [odd, { ...odd, username: "asha" }], blocked: [] })],
      [path]: [answer(odd)],
      "/api/people/role": [answer({ ...odd, role: "admin" })],
    });
    await open("/people");

    await follow(`${username} ${odd.email}`);
    await press("Make Admin");

    const [[, request]] = callsTo(fetch, "/api/people/role");
    expect(JSON.parse(String(request?.body))).toEqual({ username, role: "admin" });
  });
});

describe("Reset password", () => {
  const box = () => screen.queryByRole("dialog", { name: "Reset password for raj" });

  async function typePassword(password: string) {
    await press("Reset password");
    type("Password", password);
    await press("Save");
  }

  it("says after a second that a password is too short, and sends nothing", async () => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [RAJ]: [answer(person("approved"))] });
    await open(PAGE);
    await press("Reset password");

    type("Password", "seven77");
    await pass(999);
    expect(messageAt("Password")).toBeUndefined();
    await pass(1);
    expect(messageAt("Password")).toBe("must be at least 8 characters");

    type("Password", "eight888");
    expect(messageAt("Password")).toBeUndefined();
    expect(callsTo(fetch, "/api/people/password")).toHaveLength(0);
  });

  it("saves the new password, closes and says so, and is empty the next time", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [RAJ]: [answer(person("approved"))],
      "/api/people/password": [done],
    });
    await open(PAGE);

    await typePassword("test-password");
    await pass(500);

    const [[, request]] = callsTo(fetch, "/api/people/password");
    expect(JSON.parse(String(request?.body))).toEqual({ username: "raj", password: "test-password" });
    expect(box()).not.toBeInTheDocument();
    expect(popUps()).toHaveTextContent("Password changed");
    expect(callsTo(fetch, "/api/me")).toHaveLength(2);
    expect(callsTo(fetch, RAJ)).toHaveLength(2);
    await press("Reset password");
    expect(within(box()!).getByLabelText("Password", { selector: "input" })).toHaveValue("");
    expect(within(box()!).getByText("At least 8 characters.")).toBeInTheDocument();
  });

  it("says the password changed also when the page can't be loaded again", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [RAJ]: [answer(person("approved")), unreachable],
      "/api/people/password": [done],
    });
    await open(PAGE);

    await typePassword("test-password");

    expect(popUps()).toHaveTextContent(
      "Password changed. The page couldn't be loaded again, so it may be out of date."
    );
  });

  it("shows a refusal inside the dialog", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [RAJ]: [answer(person("approved"))],
      "/api/people/password": [refused(400, "bad_request", "must be at least 8 characters")],
    });
    await open(PAGE);

    await typePassword("short");

    expect(within(box()!).getByRole("alert")).toHaveTextContent("must be at least 8 characters");
  });

  it("loads the page again behind the dialog when the person has changed", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [RAJ]: [answer(person("approved")), answer(person("removed"))],
      "/api/people/password": [refused(409, "out_of_date", "raj isn't approved any more")],
    });
    await open(PAGE);

    await typePassword("test-password");

    expect(within(box()!).getByRole("alert")).toHaveTextContent("raj isn't approved any more");
    expect(buttons()).toEqual(["Approve again (as Viewer)"]);
  });

  it("can't be closed while saving, so the refusal is seen", async () => {
    const slow = held();
    gateway({ "/api/me": [answer(ADMIN)], [RAJ]: [answer(person("approved"))], "/api/people/password": [slow.reply] });
    await open(PAGE);
    await typePassword("test-password");

    await press("Cancel");
    fireEvent.keyDown(box()!, { key: "Escape" });
    await pass(500);
    expect(box()).toBeInTheDocument();
    await slow.release(refused(400, "bad_request", "must be at least 8 characters"));
    await pass();

    expect(within(box()!).getByRole("alert")).toHaveTextContent("must be at least 8 characters");
    await press("Cancel");
    await pass(500);
    expect(box()).not.toBeInTheDocument();
  });

  it("changes nothing on Cancel", async () => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [RAJ]: [answer(person("approved"))] });
    await open(PAGE);

    await press("Reset password");
    await press("Cancel");
    await pass(500);

    expect(box()).not.toBeInTheDocument();
    expect(fetch.mock.calls.filter(([path]) => path === "/api/people/password")).toHaveLength(0);
  });
});
