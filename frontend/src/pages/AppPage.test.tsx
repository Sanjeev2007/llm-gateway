import { toast } from "@ui-sdk/react/toast";
import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AppDetails } from "../api";
import { formatWhen } from "../shared/formatWhen";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  done,
  follow,
  gateway,
  heading,
  held,
  open,
  pass,
  press,
  refused,
  type,
  unreachable,
} from "../test-gateway";

const APP = "/api/apps/1";
const PAGE = "/apps/1";
const FULL_KEY = "gw_8f3kQ2mZ7xVbN4tRcW9a";
const KEY = { id: 4, start: "gw_8f3k…", last_looked_at: null, last_looked_by: null };
const HIDDEN = `gw_8f3k${"•".repeat(16)}`;
const CANCELLED = { id: 3, start: "gw_old1…", cancelled_by: "asha", cancelled_at: "2026-12-20T09:10:00Z" };

const app = (changes: Partial<AppDetails> = {}): AppDetails => ({
  id: 1,
  name: "Survey chat",
  deleted: false,
  last_used: null,
  price_list: "real",
  key: KEY,
  cancelled_keys: [],
  developers: [],
  budgets: [],
  limits: { requests_per_minute: 60, tokens_per_minute: 60000, max_running: 5 },
  ...changes,
});

const popUps = () => screen.getByRole("region", { name: "Notifications" });
const keyBox = () => screen.getByLabelText<HTMLInputElement>("Key", { selector: "input" });
const button = (name: string) => screen.queryByRole("button", { name });
const save = () => screen.getByRole("button", { name: "Save" });

// The "Are you sure?" box closes with a short delay.
async function confirmWith(name: "Confirm" | "Cancel") {
  await press(name);
  await pass(500);
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  act(() => toast.dismiss());
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function clipboard(writeText = vi.fn().mockResolvedValue(undefined)) {
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  return writeText;
}

describe("an app's page: details", () => {
  it("shows the name, and when it was last used", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app())] });

    await open(PAGE);

    expect(heading("Survey chat")).toBeInTheDocument();
    expect(screen.getByText("Last used", { exact: false })).toHaveTextContent("Last used never");
    expect(screen.getByLabelText("App name")).toHaveValue("Survey chat");
  });

  it("renames the app, and the title follows", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), answer(app({ name: "Comet" }))],
      [`${APP}/rename`]: [answer({ id: 1, name: "Comet" })],
    });
    await open(PAGE);
    expect(save()).toBeDisabled();

    type("App name", "Comet");
    await press("Save");

    expect(JSON.parse(String(callsTo(fetch, `${APP}/rename`)[0][1]?.body))).toEqual({ name: "Comet" });
    expect(popUps()).toHaveTextContent("Saved · logged in the audit");
    expect(heading("Comet")).toBeInTheDocument();
    expect(screen.getByLabelText("App name")).toHaveValue("Comet");
    expect(save()).toBeDisabled();
  });

  it("says a taken name is taken, and keeps what was typed", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app())],
      [`${APP}/rename`]: [refused(409, "already_taken", "app name already taken")],
    });
    await open(PAGE);

    type("App name", "Rocket");
    await press("Save");

    expect(popUps()).toHaveTextContent("app name already taken");
    expect(screen.getByLabelText("App name")).toHaveValue("Rocket");
  });

  it("asks before deleting, and then goes to Apps", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app())],
      [`${APP}/delete`]: [done],
      "/api/apps": [answer({ price_list: "real", apps: [] })],
    });
    await open(PAGE);

    await press("Delete app");
    expect(screen.getByRole("alertdialog", { name: "Delete Survey chat?" })).toHaveAccessibleDescription(
      "It can't be undone. Its key is cancelled, its top-ups stop, and its developers are taken off."
    );
    await confirmWith("Cancel");
    expect(callsTo(fetch, `${APP}/delete`)).toHaveLength(0);

    await press("Delete app");
    await confirmWith("Confirm");

    expect(callsTo(fetch, `${APP}/delete`)).toHaveLength(1);
    expect(popUps()).toHaveTextContent("App deleted · logged in the audit");
    expect(window.location.pathname).toBe("/apps");
  });

  it("keeps what's typed when the page loads again after another action", async () => {
    const reload = held();
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ key: null })), reload.reply],
      [`${APP}/key/create`]: [answer({ key: FULL_KEY })],
    });
    await open(PAGE);

    await press("Create key");
    type("App name", "Comet");
    await reload.release(answer(app()));
    await pass();

    expect(screen.getByLabelText("App name")).toHaveValue("Comet");
    expect(keyBox()).toHaveValue(FULL_KEY);
  });
});

describe("an app's page: key", () => {
  it("creates a key once, however fast it's pressed, and shows it in full with Copy", async () => {
    const create = held();
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ key: null })), answer(app())],
      [`${APP}/key/create`]: [create.reply],
    });
    await open(PAGE);
    expect(screen.getByText("No key yet. The app can't call the gateway until you create one.")).toBeInTheDocument();

    await press("Create key");
    await press("Create key");
    await create.release(answer({ key: FULL_KEY }));
    await pass();

    expect(callsTo(fetch, `${APP}/key/create`)).toHaveLength(1);
    expect(keyBox()).toHaveValue(FULL_KEY);
    expect(screen.getByText(/Copy it and give it to the developers/)).toBeInTheDocument();
    expect(button("Copy")).toBeInTheDocument();
    expect(button("Show")).not.toBeInTheDocument();
    expect(button("Cancel key")).toBeInTheDocument();
  });

  it("hides the key until Show, and again with Hide", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [
        answer(app()),
        answer(app({ key: { ...KEY, last_looked_at: new Date().toISOString(), last_looked_by: "asha" } })),
      ],
      [`${APP}/key/show`]: [answer({ key: FULL_KEY })],
    });
    await open(PAGE);
    expect(keyBox()).toHaveValue(HIDDEN);
    expect(screen.getByText(/Nobody has looked at it yet/)).toBeInTheDocument();
    expect(callsTo(fetch, `${APP}/key/show`)).toHaveLength(0);

    await press("Show");

    expect(keyBox()).toHaveValue(FULL_KEY);
    expect(popUps()).toHaveTextContent("Key shown · this look is saved in the audit");
    expect(screen.getByText(/Last looked at by asha/)).toHaveTextContent("Last looked at by asha, 0 s ago.");

    await press("Hide");

    expect(keyBox()).toHaveValue(HIDDEN);
    expect(callsTo(fetch, `${APP}/key/show`)).toHaveLength(1);
  });

  it("has hidden the key again after leaving the page", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app())],
      [`${APP}/key/show`]: [answer({ key: FULL_KEY })],
      "/api/apps": [answer({ price_list: "real", apps: [] })],
    });
    await open(PAGE);
    await press("Show");

    await follow("Apps");
    act(() => window.history.back());
    await pass(100);

    expect(keyBox()).toHaveValue(HIDDEN);
  });

  it("copies the key without showing it, and saves that as a look", async () => {
    const writeText = clipboard();
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app())],
      [`${APP}/key/show`]: [answer({ key: FULL_KEY })],
    });
    await open(PAGE);

    await press("Copy");

    expect(callsTo(fetch, `${APP}/key/show`)).toHaveLength(1);
    expect(writeText).toHaveBeenCalledWith(FULL_KEY);
    expect(popUps()).toHaveTextContent("Copied");
    expect(keyBox()).toHaveValue(HIDDEN);
    expect(callsTo(fetch, APP)).toHaveLength(2); // "last looked at" is asked for again
  });

  it("shows the key when the browser won't copy it", async () => {
    clipboard(vi.fn().mockRejectedValue(new Error("NotAllowedError")));
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app())],
      [`${APP}/key/show`]: [answer({ key: FULL_KEY })],
    });
    await open(PAGE);

    await press("Copy");

    expect(popUps()).toHaveTextContent("The browser didn't let it be copied. Copy it from the box.");
    expect(keyBox()).toHaveValue(FULL_KEY);
  });

  it("asks before cancelling the key on the screen, then lists it as cancelled", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), answer(app({ key: null, cancelled_keys: [CANCELLED] }))],
      [`${APP}/key/cancel`]: [done],
    });
    await open(PAGE);

    await press("Cancel key");
    expect(screen.getByRole("alertdialog", { name: "Cancel Survey chat's key?" })).toHaveAccessibleDescription(
      "The app stops working at once, until a new key is created."
    );
    await confirmWith("Cancel");
    expect(callsTo(fetch, `${APP}/key/cancel`)).toHaveLength(0);

    await press("Cancel key");
    await confirmWith("Confirm");

    expect(JSON.parse(String(callsTo(fetch, `${APP}/key/cancel`)[0][1]?.body))).toEqual({ key_id: 4 });
    expect(popUps()).toHaveTextContent("Key cancelled · logged in the audit");
    const [, row] = screen.getAllByRole("row");
    expect(row).toHaveTextContent(`gw_old1…asha${formatWhen(CANCELLED.cancelled_at)}`);
    expect(button("Create key")).toBeInTheDocument();
  });

  it.each([
    ["Show", `${APP}/key/show`, refused(404, "not_found", "This app has no working key"), "This app has no working key"],
    ["Cancel key", `${APP}/key/cancel`, refused(409, "out_of_date", "This key was replaced by a new one"),
      "This key was replaced by a new one"],
  ])("when %s no longer fits, says so and loads the page again", async (name, path, refusal, message) => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), answer(app({ key: { ...KEY, id: 5, start: "gw_new1…" } }))],
      [path]: [refusal],
    });
    await open(PAGE);

    await press(name);
    if (name === "Cancel key") await confirmWith("Confirm");

    expect(popUps()).toHaveTextContent(message);
    expect(callsTo(fetch, APP)).toHaveLength(2);
    expect(keyBox()).toHaveValue(`gw_new1${"•".repeat(16)}`);
  });

  it("stops showing a key that was replaced meanwhile", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), answer(app()), answer(app({ key: { ...KEY, id: 5, start: "gw_new1…" } }))],
      [`${APP}/key/show`]: [answer({ key: FULL_KEY })],
      [`${APP}/rename`]: [answer({ id: 1, name: "Comet" })],
    });
    await open(PAGE);
    await press("Show");

    type("App name", "Comet");
    await press("Save");

    expect(keyBox()).toHaveValue(`gw_new1${"•".repeat(16)}`);
  });

  it("shows a dash for keys that can't be unlocked, and says why one can't be shown", async () => {
    const unreadable = { id: 3, start: null, cancelled_by: null, cancelled_at: null };
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ key: { ...KEY, start: null }, cancelled_keys: [unreadable] }))],
      [`${APP}/key/show`]: [refused(500, "key_unreadable", "This key can't be shown")],
    });
    await open(PAGE);
    expect(keyBox()).toHaveValue("—");
    const [, row] = screen.getAllByRole("row");
    expect(row).toHaveTextContent("———");

    await press("Show");

    expect(popUps()).toHaveTextContent("This key can't be shown");
    expect(keyBox()).toHaveValue("—");
  });
});

const SAM = { id: 7, name: "Sam", email: "sam@example.com" };
const LEA = { id: 8, name: "Lea", email: "lea@example.com" };
const emailBox = (name: string) => screen.getByLabelText<HTMLInputElement>(`${name}'s email`);
// The Save and Remove of one developer's row.
const inRow = (name: string) => within(emailBox(name).closest("tr")!);
const pressInRow = async (name: string, button: string) => {
  fireEvent.click(inRow(name).getByRole("button", { name: button }));
  await pass();
};
const bodyOf = (fetch: ReturnType<typeof gateway>, path: string) => JSON.parse(String(callsTo(fetch, path)[0][1]?.body));

describe("an app's page: developers", () => {
  it("adds a developer, and empties the boxes", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), answer(app({ developers: [SAM] }))],
      [`${APP}/developers`]: [answer({ developers: [SAM] })],
    });
    await open(PAGE);
    expect(screen.getByText("No developers.")).toBeInTheDocument();

    type("Developer name", " Sam ");
    type("Developer email", "sam@example.com");
    await press("+ Add developer");

    expect(bodyOf(fetch, `${APP}/developers`)).toEqual({ name: "Sam", email: "sam@example.com" });
    expect(popUps()).toHaveTextContent("Developer added");
    expect(emailBox("Sam")).toHaveValue("sam@example.com");
    expect(screen.getByLabelText("Developer name")).toHaveValue("");
    expect(screen.getByLabelText("Developer email")).toHaveValue("");
  });

  it("says why a developer can't be added, and keeps what was typed", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ developers: [SAM] }))],
      [`${APP}/developers`]: [refused(409, "already_taken", "Sam is already on this app")],
    });
    await open(PAGE);

    type("Developer name", "Sam");
    type("Developer email", "sam@example.com");
    await press("+ Add developer");

    expect(popUps()).toHaveTextContent("Sam is already on this app");
    expect(screen.getByLabelText("Developer name")).toHaveValue("Sam");
    expect(screen.getByLabelText("Developer email")).toHaveValue("sam@example.com");
  });

  it("saves one row's new email, and Save is off until it's changed", async () => {
    const changed = { ...SAM, email: "sam@new.example" };
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ developers: [LEA, SAM] })), answer(app({ developers: [LEA, changed] }))],
      ["/api/developers/7/email"]: [answer(changed)],
    });
    await open(PAGE);
    expect(inRow("Sam").getByRole("button", { name: "Save" })).toBeDisabled();

    type("Sam's email", "sam@new.example");
    type("Lea's email", "lea@typed.example");
    await pressInRow("Sam", "Save");

    expect(bodyOf(fetch, "/api/developers/7/email")).toEqual({ email: "sam@new.example" });
    expect(popUps()).toHaveTextContent("Email saved · every app they are on shows it");
    expect(inRow("Sam").getByRole("button", { name: "Save" })).toBeDisabled();
    expect(emailBox("Lea")).toHaveValue("lea@typed.example"); // another row keeps what's typed in it
  });

  it("says a taken email is taken, and keeps what was typed", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ developers: [SAM] }))],
      ["/api/developers/7/email"]: [refused(409, "already_taken", "another developer has this email")],
    });
    await open(PAGE);

    type("Sam's email", "lea@example.com");
    await pressInRow("Sam", "Save");

    expect(popUps()).toHaveTextContent("another developer has this email");
    expect(emailBox("Sam")).toHaveValue("lea@example.com");
  });

  it.each([
    [KEY, "The app's key is cancelled and a new one is made. You need to send it to the others.", true,
      "Developer removed · copy the new key"],
    [null, "The app has no working key, so no new one is made.", false, "Developer removed"],
  ])("asks before removing, saying what happens to the key %#", async (key, text, made, message) => {
    const newKey = key && { ...key, id: 5, start: "gw_new1…" };
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ key, developers: [SAM] })), answer(app({ key: newKey }))],
      [`${APP}/developers/7/remove`]: [answer({ developers: [], new_key_made: made })],
    });
    await open(PAGE);

    await pressInRow("Sam", "Remove");
    expect(screen.getByRole("alertdialog", { name: "Remove Sam from Survey chat?" })).toHaveAccessibleDescription(text);
    await confirmWith("Cancel");
    expect(callsTo(fetch, `${APP}/developers/7/remove`)).toHaveLength(0);

    await pressInRow("Sam", "Remove");
    await confirmWith("Confirm");

    expect(callsTo(fetch, `${APP}/developers/7/remove`)).toHaveLength(1);
    expect(popUps().textContent).toContain(message);
    expect(screen.getByText("No developers.")).toBeInTheDocument();
    if (made) {
      // Only its start: the admin presses Show to see it, which is a look.
      expect(keyBox()).toHaveValue(`gw_new1${"•".repeat(16)}`);
      expect(callsTo(fetch, `${APP}/key/show`)).toHaveLength(0);
    }
  });
});

describe("an app's page for a viewer", () => {
  it("lists the developers with their emails, and nothing to press", async () => {
    gateway({ "/api/me": [answer(VIEWER)], [APP]: [answer(app({ developers: [LEA, SAM] }))] });

    await open(PAGE);

    expect(screen.getByRole("row", { name: /Lea/ })).toHaveTextContent("lea@example.com");
    expect(screen.getByRole("row", { name: /Sam/ })).toHaveTextContent("sam@example.com");
    expect(screen.queryByRole("button", { name: /Save|Remove|Add/ })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/email|Developer/)).not.toBeInTheDocument();
  });

  it("has the name, the start of the key and the cancelled keys, and nothing to press or type in", async () => {
    const key = { id: 4, start: "gw_8f3k…" };
    gateway({ "/api/me": [answer(VIEWER)], [APP]: [answer(app({ key, cancelled_keys: [CANCELLED] }))] });

    await open(PAGE);

    expect(heading("Survey chat")).toBeInTheDocument();
    expect(screen.getByText("gw_8f3k…")).toBeInTheDocument();
    expect(screen.getByText("gw_old1…")).toBeInTheDocument();
    const page = within(document.querySelector<HTMLElement>(".app-page")!);
    expect(page.queryByRole("button")).not.toBeInTheDocument();
    expect(page.queryByRole("textbox")).not.toBeInTheDocument();
    expect(page.queryByText(/looked/)).not.toBeInTheDocument();
  });
});

describe("an app's page that can't be shown", () => {
  it.each([
    ["/apps/99", "/api/apps/99", refused(404, "not_found", "There is no such app")],
    ["/apps/abc", "/api/apps/abc", refused(400, "bad_request", "app_id: Input should be a valid integer")],
    ["/apps/1%2F2", "/api/apps/1%2F2", () => Response.json({ detail: "Not Found" }, { status: 404 })],
  ])("says the app at %s isn't found, with a link to Apps", async (address, path, reply) => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [path]: [reply],
      "/api/apps": [answer({ price_list: "real", apps: [] })],
    });

    await open(address);

    expect(heading("App not found")).toBeInTheDocument();
    await follow("Go to Apps");
    expect(window.location.pathname).toBe("/apps");
  });

  it("says the gateway can't be reached, and tries again", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [unreachable, answer(app())] });
    await open(PAGE);
    expect(heading("Can't reach the gateway")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await pass();

    expect(heading("Survey chat")).toBeInTheDocument();
  });
});
