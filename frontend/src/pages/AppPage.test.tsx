import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi, onTestFinished } from "vitest";
import type { AppDetails, UsageReport, UsageTotals } from "../api";
import { formatWhen } from "../shared/formatWhen";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  confirmWith,
  done,
  fakeTimersForEachTest,
  follow,
  followInMenu,
  gateway,
  heading,
  held,
  loggedOut,
  messageAt,
  open,
  pass,
  pickFrom,
  popUps,
  press,
  refused,
  type,
  type Reply,
  unreachable,
  whereAmI,
  USAGE_TOTAL as TOTAL,
} from "../test-gateway";

const APP = "/api/apps/1";
const PAGE = "/apps/1?tab=settings"; // what an app's page is opened on for everything but its usage
const FULL_KEY = "gw_8f3kQ2mZ7xVbN4tRcW9a";
const KEY = { id: 4, start: "gw_8f3k…", last_looked_at: null, last_looked_by: null };
const HIDDEN = `gw_8f3k${"•".repeat(16)}`;
const DOWN = { key: "provider_down:openai", kind: "provider_down", provider: "openai" };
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
  default_model: "gpt-6-luna",
  ...changes,
});

const bodyOf = (fetch: ReturnType<typeof gateway>, path: string) => JSON.parse(String(callsTo(fetch, path)[0][1]?.body));
const NOT_LOADED = "The page couldn't be loaded again, so it may be out of date.";
const RULE = "must be dollars from 0 to 1,000,000, with at most 2 decimals, like 50.00";
const keyBox = () => screen.getByLabelText<HTMLInputElement>("Key", { selector: "input" });
const button = (name: string) => screen.queryByRole("button", { name });
// Several boxes have a Save of their own, so it's asked for by the title above its box.
const inSection = (title: string) =>
  within(screen.getByRole("heading", { level: 2, name: new RegExp(`^${title}`) }).nextElementSibling as HTMLElement);
// Save is only there after a change.
const save = (title = "Details") => inSection(title).queryByRole("button", { name: "Save" });
async function pressSave(title = "Details") {
  fireEvent.click(save(title)!);
  await pass();
}

fakeTimersForEachTest();
afterEach(() => vi.unstubAllGlobals());

function clipboard(writeText = vi.fn().mockResolvedValue(undefined)) {
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  return writeText;
}

describe("an app's page: details", () => {
  it("shows the name, and that it was never used", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app())] });

    await open(PAGE);

    expect(heading("Survey chat")).toBeInTheDocument();
    expect(screen.getByText("Never used")).toBeInTheDocument();
    expect(screen.queryByText("Last used", { exact: false })).not.toBeInTheDocument();
    expect(screen.getByLabelText("App name")).toHaveValue("Survey chat");
  });

  it("names the app after its list in the top line, once it's loaded and as it's renamed", async () => {
    const first = held();
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [first.reply, answer(app({ name: "Comet" }))],
      [`${APP}/rename`]: [answer({ id: 1, name: "Comet" })],
    });
    await open(PAGE);
    expect(whereAmI()).toHaveTextContent(/^Apps$/);

    await first.release(answer(app()));
    expect(whereAmI()).toHaveTextContent("Apps/Survey chat");
    expect(within(whereAmI()).getByRole("link", { name: "Apps" })).toHaveAttribute("href", "/apps");
    expect(within(whereAmI()).getByTitle("Survey chat")).toBeInTheDocument();

    type("App name", "Comet");
    await pressSave();

    expect(whereAmI()).toHaveTextContent("Apps/Comet");
  });

  it("says when it was last used", async () => {
    vi.setSystemTime(new Date("2026-12-23T12:00:00Z"));
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ last_used: "2026-12-23T11:58:00Z" }))] });

    await open(PAGE);

    expect(screen.getByText("Last used", { exact: false })).toHaveTextContent("Last used 2 min ago");
  });

  it("renames the app, and the title follows", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), answer(app({ name: "Comet" }))],
      [`${APP}/rename`]: [answer({ id: 1, name: "Comet" })],
    });
    await open(PAGE);
    expect(save()).not.toBeInTheDocument();

    type("App name", "Comet");
    await pressSave();

    expect(bodyOf(fetch, `${APP}/rename`)).toEqual({ name: "Comet" });
    expect(popUps()).toHaveTextContent("Saved · logged in the audit");
    expect(heading("Comet")).toBeInTheDocument();
    expect(screen.getByLabelText("App name")).toHaveValue("Comet");
    expect(save()).not.toBeInTheDocument();
  });

  it("says a taken name is taken, and keeps what was typed", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app())],
      [`${APP}/rename`]: [refused(409, "already_taken", "app name already taken")],
    });
    await open(PAGE);

    type("App name", "Rocket");
    await pressSave();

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

  it.each([
    ["a new alert's link leads to another page", answer({ alerts: [DOWN], more: 0 }), "/providers"],
    ["the login ended", loggedOut, "/"],
  ])("closes the question unanswered when %s", async (_, nextAlerts, path) => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app())],
      "/api/alerts": [answer({ alerts: [], more: 0 }), nextAlerts],
    });
    await open(PAGE);
    await press("Delete app");

    await pass(30_000);
    const alert = screen.queryByRole("link", { name: /OpenAI is marked down/ });
    if (alert) fireEvent.click(alert);
    await pass(500);

    expect(window.location.pathname).toBe(path);
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(callsTo(fetch, `${APP}/delete`)).toHaveLength(0);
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

    // The list's link in the top line: the menu has one of the same name.
    fireEvent.click(within(whereAmI()).getByRole("link", { name: "Apps" }));
    await pass();
    expect(whereAmI()).toHaveTextContent(/^Apps$/);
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
    expect(popUps()).toHaveTextContent("Key copied · this look is saved in the audit");
    expect(keyBox()).toHaveValue(HIDDEN);
    expect(callsTo(fetch, APP)).toHaveLength(2); // "last looked at" is asked for again
  });

  it("copies a key that was just created without asking for it, so without a look", async () => {
    const writeText = clipboard();
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ key: null })), answer(app())],
      [`${APP}/key/create`]: [answer({ key: FULL_KEY })],
    });
    await open(PAGE);
    await press("Create key");

    await press("Copy");

    expect(writeText).toHaveBeenCalledWith(FULL_KEY);
    expect(popUps().textContent).toContain("Copied");
    expect(popUps().textContent).not.toContain("look");
    expect(callsTo(fetch, `${APP}/key/show`)).toHaveLength(0);
  });

  it("keeps a new key on screen, to copy, when the page can't be loaded again", async () => {
    const writeText = clipboard();
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ key: null })), unreachable],
      [`${APP}/key/create`]: [answer({ key: FULL_KEY })],
    });
    await open(PAGE);
    type("App name", "Typed, not saved");

    await press("Create key");

    expect(popUps()).toHaveTextContent(`Key created · logged in the audit. ${NOT_LOADED}`);
    expect(heading("Survey chat")).toBeInTheDocument();
    expect(screen.getByLabelText("App name")).toHaveValue("Typed, not saved");
    expect(keyBox()).toHaveValue(FULL_KEY);
    expect(button("Create key")).not.toBeInTheDocument();
    await press("Copy");
    expect(writeText).toHaveBeenCalledWith(FULL_KEY);
  });

  it("drops the key in hand as soon as it's cancelled, before the page has loaded again", async () => {
    const reload = held();
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ key: null })), answer(app()), reload.reply],
      [`${APP}/key/create`]: [answer({ key: FULL_KEY })],
      [`${APP}/key/cancel`]: [done],
    });
    await open(PAGE);
    await press("Create key");
    expect(keyBox()).toHaveValue(FULL_KEY);

    await press("Cancel key");
    await confirmWith("Confirm");

    expect(keyBox()).toHaveValue(HIDDEN);
    await reload.release(answer(app({ key: null })));
  });

  it("can be hidden while the page is still loading after Show", async () => {
    const reload = held();
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), reload.reply],
      [`${APP}/key/show`]: [answer({ key: FULL_KEY })],
    });
    await open(PAGE);
    await press("Show");

    await press("Hide");

    expect(keyBox()).toHaveValue(HIDDEN);
    await reload.release(answer(app()));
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

    expect(bodyOf(fetch, `${APP}/key/cancel`)).toEqual({ key_id: 4 });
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

  it("keeps a refusal's words when the page can't be loaded again after it", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), unreachable],
      [`${APP}/key/cancel`]: [refused(409, "out_of_date", "This key was replaced by a new one")],
    });
    await open(PAGE);

    await press("Cancel key");
    await confirmWith("Confirm");

    expect(popUps()).toHaveTextContent(`This key was replaced by a new one. ${NOT_LOADED}`);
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
    await pressSave();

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
    await press("Add developer");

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
    await press("Add developer");

    expect(popUps()).toHaveTextContent("Sam is already on this app");
    expect(screen.getByLabelText("Developer name")).toHaveValue("Sam");
    expect(screen.getByLabelText("Developer email")).toHaveValue("sam@example.com");
  });

  it("saves one row's new email, and Save is only there once it's changed", async () => {
    const changed = { ...SAM, email: "sam@new.example" };
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ developers: [LEA, SAM] })), answer(app({ developers: [LEA, changed] }))],
      ["/api/developers/7/email"]: [answer(changed)],
    });
    await open(PAGE);
    expect(inRow("Sam").queryByRole("button", { name: "Save" })).not.toBeInTheDocument();

    type("Sam's email", "sam@new.example");
    type("Lea's email", "lea@typed.example");
    await pressInRow("Sam", "Save");

    expect(bodyOf(fetch, "/api/developers/7/email")).toEqual({ email: "sam@new.example" });
    expect(popUps()).toHaveTextContent("Email saved · every app they are on shows it");
    expect(inRow("Sam").queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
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

  it("drops a key in hand when a removal made a new one, also when the page can't be loaded again", async () => {
    const writeText = clipboard();
    const newKey = "gw_new1Q2mZ7xVbN4tRcW9a";
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ key: null, developers: [SAM] })), answer(app({ developers: [SAM] })), unreachable],
      [`${APP}/key/create`]: [answer({ key: FULL_KEY })],
      [`${APP}/developers/7/remove`]: [answer({ developers: [], new_key_made: true })],
      [`${APP}/key/show`]: [answer({ key: newKey })],
    });
    await open(PAGE);
    await press("Create key");
    expect(keyBox()).toHaveValue(FULL_KEY);

    await pressInRow("Sam", "Remove");
    await confirmWith("Confirm");
    expect(keyBox()).toHaveValue(HIDDEN);
    expect(popUps()).toHaveTextContent(`Developer removed · copy the new key. ${NOT_LOADED}`);

    await press("Copy");
    expect(writeText).toHaveBeenCalledExactlyOnceWith(newKey);
    expect(popUps()).toHaveTextContent(`Key copied · this look is saved in the audit. ${NOT_LOADED}`);
  });

  it("removes nobody when the key changed meanwhile, says so and loads the page again", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ key: null, developers: [SAM] })), answer(app({ developers: [SAM] }))],
      [`${APP}/developers/7/remove`]: [refused(409, "out_of_date", "This app's key changed meanwhile")],
    });
    await open(PAGE);

    await pressInRow("Sam", "Remove");
    await confirmWith("Confirm");

    expect(popUps()).toHaveTextContent("This app's key changed meanwhile");
    expect(emailBox("Sam")).toBeInTheDocument();
    expect(keyBox()).toHaveValue(HIDDEN);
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
    expect(bodyOf(fetch, `${APP}/developers/7/remove`)).toEqual({
      key_id: key?.id ?? null,
    });
    expect(popUps().textContent).toContain(message);
    expect(screen.getByText("No developers.")).toBeInTheDocument();
    if (made) {
      // Only its start: the admin presses Show to see it, which is a look.
      expect(keyBox()).toHaveValue(`gw_new1${"•".repeat(16)}`);
      expect(callsTo(fetch, `${APP}/key/show`)).toHaveLength(0);
    }
  });
});

const budget = (changes: Partial<AppDetails["budgets"][number]> = {}): AppDetails["budgets"][number] => ({
  provider: "openai",
  monthly_amount: "50.00",
  alert_amount: "10.00",
  left: "72.15",
  reserved: "1.10",
  in_warning: false,
  months: [
    { starts_on: "2026-12-23", added: "50.00", spent: "3.50", ended: false },
    { starts_on: "2026-11-23", added: "50.00", spent: "24.35", ended: true },
    { starts_on: "2026-10-23", added: "40.00", spent: "0.0001024", ended: true },
  ],
  ...changes,
});
const BUDGETS = [
  budget(),
  budget({ provider: "anthropic", monthly_amount: "0.00", alert_amount: null, left: "0.00", reserved: "0.00" }),
  budget({ provider: "northwind" }),
];
const WHEN_IT_COUNTS = "A higher monthly amount counts right away. A lower one counts from the next month.";
const box = (label: string) => screen.getByLabelText<HTMLInputElement>(label);
const allEnded = (changes: AppDetails["budgets"][number]) => ({
  ...changes,
  months: changes.months.map((month) => ({ ...month, ended: true })),
});
const block = (provider: string) =>
  within(screen.getByText(provider, { selector: "b" }).closest<HTMLElement>(".frow")!);

describe("an app's page: budgets", () => {
  it("shows each provider's amounts, what's left and reserved, and each past month", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ budgets: BUDGETS }))] });

    await open(PAGE);

    expect(box("OpenAI monthly amount")).toHaveValue("50.00");
    expect(box("OpenAI alert when left drops to")).toHaveValue("10.00");
    expect(box("Anthropic alert when left drops to")).toHaveValue("");
    expect(block("OpenAI").getByText("$72.15 left")).toBeInTheDocument();
    expect(block("OpenAI").getByText(/reserved by requests still waiting/)).toHaveTextContent(
      "$72.15 left · $1.10 reserved by requests still waiting"
    );
    expect(block("OpenAI").getByText(/^Past months/)).toHaveTextContent(
      "Past months: From 23 Nov 2026 spent $24.35 of $50.00 · From 23 Oct 2026 spent $0.0001 of $40.00"
    );
    expect(screen.getAllByText("Unspent money carries into next month.")).toHaveLength(1);
    expect(screen.queryByText("Demo prices")).not.toBeInTheDocument();
  });

  // By the same rule as "Budget this month" on the Usage tab.
  it.each([
    ["a live app's as nothing", false, "100%"],
    ["a deleted app's as spent", true, "20%"],
  ])("draws the bar with an ended month's spending of %s", async (_, deleted, leftPart) => {
    const months = [{ starts_on: "2026-10-23", added: "100.00", spent: "80.00", ended: true }];
    const stopped = budget({ monthly_amount: "0.00", left: "20.00", reserved: "0.00", months });
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ deleted, budgets: [stopped] }))] });

    await open(PAGE);

    expect(document.querySelector<HTMLElement>(".budgets .bar i")!.style.width).toBe(leftPart);
  });

  it("says nothing of past months before the first one has ended", async () => {
    const first = budget({ months: budget().months.slice(0, 1) });
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ budgets: [first] }))] });

    await open(PAGE);

    expect(screen.queryByText(/Past months/)).not.toBeInTheDocument();
  });

  const warned = (changes: Partial<AppDetails["budgets"][number]>) => budget({ in_warning: true, ...changes });
  it.each([
    ["low", warned({ left: "10.00" }), "Low"],
    // A $0 one gets no new month either, but it hasn't stopped.
    ["low at $0 a month, its month over", allEnded(warned({ monthly_amount: "0.00", left: "5.00" })), "Low"],
    ["stopped with money left", allEnded(warned({ left: "50.00" })), "Top-ups stopped"],
    ["stopped with less left than its alert amount", allEnded(warned({ left: "1.00" })), "Top-ups stopped"],
    ["stopped with no alert amount", allEnded(warned({ alert_amount: null })), "Top-ups stopped"],
    ["with no alert", budget({ left: "1.00" }), null],
  ])("marks a budget that's %s", async (_, one, mark) => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ budgets: [one] }))] });

    await open(PAGE);

    expect(document.querySelector(".budgets .pill.warn")?.textContent ?? null).toBe(mark);
  });

  const LINKS = {
    budgets: { kind: "low_budget", provider: "openai", left: "1.00", alert_amount: "2.00" },
    limits: { kind: "app_limited", limit: "max_running" },
  };

  // The app's page, with one alert about it, and each heading that was scrolled to.
  async function openWithAlert(part: keyof typeof LINKS, address: string, ...pages: Reply[]) {
    const scrolled: string[] = [];
    HTMLElement.prototype.scrollIntoView = function (this: HTMLElement) {
      scrolled.push(this.id);
    };
    onTestFinished(() => void Reflect.deleteProperty(HTMLElement.prototype, "scrollIntoView"));
    const alert = { key: "a", app: { id: 1, name: "Survey chat" }, ...LINKS[part] };
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: pages,
      "/api/apps/1/usage?timeframe=1-month": [answer(usage())],
      "/api/alerts": [answer({ alerts: [alert], more: 0 })],
    });
    await open(address);
    const follow = async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Notifications/ }));
      await pass(50);
      fireEvent.click(within(screen.getByRole("dialog", { name: "Notifications" })).getByRole("link"));
      await pass(500);
    };
    return { fetch, scrolled, follow };
  }

  it.each(["budgets", "limits"] as const)("scrolls to the %s when opened at an address that asks for them", async (part) => {
    const { fetch, scrolled } = await openWithAlert(part, `/apps/1?tab=settings#${part}`, answer(app()));

    expect(scrolled).toEqual([part]);
    expect(callsTo(fetch, APP)).toHaveLength(1);
  });

  it.each(["budgets", "limits"] as const)("shows the %s, loaded anew, when an alert's link is followed", async (part) => {
    const fresh = app({ budgets: [budget({ in_warning: true, left: "1.00", alert_amount: "2.00" })] });
    const { fetch, scrolled, follow } = await openWithAlert(part, "/apps/1", answer(app()), answer(fresh));
    expect(screen.getByRole("tab", { name: "Usage" })).toHaveAttribute("aria-selected", "true");

    await follow();

    expect(screen.getByRole("tab", { name: "Settings" })).toHaveAttribute("aria-selected", "true");
    expect(scrolled).toEqual([part]);
    expect(callsTo(fetch, APP)).toHaveLength(2);
    expect(document.querySelector(".budgets .pill.warn")).toHaveTextContent("Low");

    // Again, on the part it leads to.
    await follow();
    expect(scrolled).toEqual([part, part]);
    expect(callsTo(fetch, APP)).toHaveLength(3);
  });

  it("says once when a new monthly amount counts", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ budgets: BUDGETS }))] });

    await open(PAGE);

    expect(screen.getAllByText(WHEN_IT_COUNTS)).toHaveLength(1);
  });

  it("shows the new amount left after a save, without a reload", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [
        answer(app({ budgets: [budget({ left: "0.10" })] })),
        answer(app({ budgets: [budget({ monthly_amount: "60.00", left: "10.10" })] })),
      ],
      [`${APP}/budgets`]: [answer({ budgets: [] })],
    });
    await open(PAGE);

    type("OpenAI monthly amount", "60");
    await pressSave("Budgets");

    expect(block("OpenAI").getByText("$10.10 left")).toBeInTheDocument();
  });

  it("says once that the prices are demo prices", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ price_list: "demo", budgets: BUDGETS }))] });

    await open(PAGE);

    expect(screen.getAllByText("Demo prices")).toHaveLength(1); // at the top
  });

  it("drops a box typed back to its old amount during a save, so a later Save can't undo another's", async () => {
    const saving = held();
    const anthropic = (monthly_amount: string) => budget({ provider: "anthropic", monthly_amount });
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [
        answer(app({ budgets: [budget(), anthropic("50.00")] })),
        answer(app({ budgets: [budget({ monthly_amount: "60.00" }), anthropic("80.00")] })),
      ],
      [`${APP}/budgets`]: [saving.reply],
    });
    await open(PAGE);
    type("OpenAI monthly amount", "60");
    await pressSave("Budgets");

    type("Anthropic monthly amount", "60");
    type("Anthropic monthly amount", "50.00");
    fireEvent.blur(box("Anthropic monthly amount"));
    await saving.release(answer({ budgets: [] }));
    await pass();

    expect(box("Anthropic monthly amount")).toHaveValue("80.00");
    expect(save("Budgets")).not.toBeInTheDocument();
  });

  // "50.00" is forgotten as it's typed, and "50" only as the box is left.
  it.each(["50.00", "50"])("keeps an undo typed as %s while a new amount was being saved", async (undo) => {
    const saving = held();
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ budgets: [budget()] })), answer(app({ budgets: [budget({ monthly_amount: "60.00" })] }))],
      [`${APP}/budgets`]: [saving.reply],
    });
    await open(PAGE);
    type("OpenAI monthly amount", "60");
    await pressSave("Budgets");

    type("OpenAI monthly amount", undo);
    fireEvent.blur(box("OpenAI monthly amount"));
    await saving.release(answer({ budgets: [] }));
    await pass();

    expect(box("OpenAI monthly amount")).toHaveValue(undo);
    expect(save("Budgets")).toBeInTheDocument();
  });

  it("says in one pop-up that budgets were saved and the page couldn't be loaded again", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ budgets: BUDGETS })), unreachable],
      [`${APP}/budgets`]: [answer({ budgets: [] })],
    });
    await open(PAGE);

    type("OpenAI monthly amount", "20");
    await pressSave("Budgets");

    expect(popUps()).toHaveTextContent(`Budgets saved · logged in the audit. ${NOT_LOADED}`);
  });

  it("says nothing about loading again once Login has replaced the page", async () => {
    const reload = held();
    gateway({
      "/api/me": [answer(ADMIN), loggedOut],
      [APP]: [answer(app({ budgets: BUDGETS })), reload.reply],
      [`${APP}/budgets`]: [answer({ budgets: [] })],
    });
    await open(PAGE);
    type("OpenAI monthly amount", "20");
    await pressSave("Budgets");

    await follow("Usage");
    await reload.release(loggedOut);

    expect(screen.getByRole("button", { name: "Log in" })).toBeInTheDocument();
    expect(popUps()).not.toHaveTextContent("loaded again");
  });

  it("sends only the changed providers, with an empty alert level as none", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [
        answer(app({ budgets: BUDGETS })),
        answer(app({ budgets: [budget({ monthly_amount: "20.00", alert_amount: null }), ...BUDGETS.slice(1)] })),
      ],
      [`${APP}/budgets`]: [answer({ budgets: [] })],
    });
    await open(PAGE);
    expect(save("Budgets")).not.toBeInTheDocument();

    type("Northwind AI monthly amount", "50"); // the same amount, written another way
    expect(save("Budgets")).not.toBeInTheDocument();
    type("OpenAI monthly amount", "20");
    type("OpenAI alert when left drops to", " ");
    await pressSave("Budgets");

    expect(bodyOf(fetch, `${APP}/budgets`)).toEqual({
      budgets: [{ provider: "openai", monthly_amount: "20", alert_amount: null }],
    });
    expect(popUps()).toHaveTextContent("Budgets saved · logged in the audit");
    expect(box("OpenAI monthly amount")).toHaveValue("20.00");
    expect(save("Budgets")).not.toBeInTheDocument();
  });

  it("lists the newest month too once it has ended, as a stopped budget's has", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ budgets: [allEnded(budget())] }))] });

    await open(PAGE);

    expect(block("OpenAI").getByText(/^Past months/)).toHaveTextContent("From 23 Dec 2026 spent $3.50 of $50.00");
  });

  it("sends only the box that was changed, so another admin's change of the other stays", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ budgets: BUDGETS })), answer(app({ budgets: [budget({ alert_amount: "20.00" })] }))],
      [`${APP}/rename`]: [answer({ id: 1, name: "Comet" })],
      [`${APP}/budgets`]: [answer({ budgets: [] })],
    });
    await open(PAGE);
    type("OpenAI monthly amount", "60");

    type("App name", "Comet");
    await pressSave(); // the page loads again, with the alert level someone else set
    expect(box("OpenAI alert when left drops to")).toHaveValue("20.00");
    await pressSave("Budgets");

    expect(bodyOf(fetch, `${APP}/budgets`)).toEqual({ budgets: [{ provider: "openai", monthly_amount: "60" }] });
  });

  it("forgets a box that says the saved amount again", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ budgets: BUDGETS })), answer(app({ budgets: [budget({ monthly_amount: "70.00" })] }))],
      [`${APP}/rename`]: [answer({ id: 1, name: "Comet" })],
    });
    await open(PAGE);
    type("OpenAI monthly amount", "60");
    type("OpenAI monthly amount", "50.00");
    type("OpenAI alert when left drops to", "10"); // the same amount, written another way
    expect(box("OpenAI alert when left drops to")).toHaveValue("10");
    fireEvent.blur(box("OpenAI alert when left drops to"));
    expect(box("OpenAI alert when left drops to")).toHaveValue("10.00");

    type("App name", "Comet");
    await pressSave();

    expect(box("OpenAI monthly amount")).toHaveValue("70.00");
    expect(save("Budgets")).not.toBeInTheDocument();
  });

  it("says by the box what is wrong with an amount, and sends nothing", async () => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ budgets: BUDGETS }))] });
    await open(PAGE);

    type("Anthropic monthly amount", "-5");
    type("Northwind AI monthly amount", "");
    type("Northwind AI alert when left drops to", "1.005");
    await pressSave("Budgets");

    expect(box("Anthropic monthly amount")).toHaveAccessibleDescription(RULE);
    expect(box("Northwind AI monthly amount")).toHaveAccessibleDescription("amount needed");
    expect(box("Northwind AI alert when left drops to")).toHaveAccessibleDescription(RULE);
    expect(box("OpenAI monthly amount")).not.toHaveAttribute("aria-invalid");
    expect(box("Anthropic monthly amount")).toHaveFocus();
    expect(callsTo(fetch, `${APP}/budgets`)).toHaveLength(0);

    type("Anthropic monthly amount", "5"); // its message goes, the others' stay
    expect(box("Anthropic monthly amount")).not.toHaveAttribute("aria-invalid");
    expect(box("Northwind AI monthly amount")).toHaveAccessibleDescription("amount needed");
  });

  it("pops up what the gateway refuses, and keeps what was typed", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ budgets: BUDGETS }))],
      [`${APP}/budgets`]: [refused(409, "out_of_date", "This app was deleted")],
    });
    await open(PAGE);

    type("OpenAI monthly amount", "5");
    await pressSave("Budgets");

    expect(popUps()).toHaveTextContent("This app was deleted");
    expect(box("OpenAI monthly amount")).toHaveValue("5");
  });

  it("has boxes for a provider the app has no budget at, to give it one", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ budgets: [BUDGETS[2]] }))],
      [`${APP}/budgets`]: [answer({ budgets: [] })],
    });
    await open(PAGE);
    expect(screen.getByText("No budget, so the app can't use OpenAI.")).toBeInTheDocument();

    type("OpenAI alert when left drops to", "1");
    await pressSave("Budgets");
    expect(box("OpenAI monthly amount")).toHaveAccessibleDescription("amount needed");
    expect(callsTo(fetch, `${APP}/budgets`)).toHaveLength(0);

    type("OpenAI alert when left drops to", "");
    type("OpenAI monthly amount", "0");
    await pressSave("Budgets");

    expect(bodyOf(fetch, `${APP}/budgets`)).toEqual({ budgets: [{ provider: "openai", monthly_amount: "0" }] });
  });
});

describe("an app's page: the alert slider", () => {
  const five = (alert_amount: string | null) => app({ budgets: [budget({ monthly_amount: "5.00", alert_amount })] });
  const slider = () => screen.getByRole("slider", { name: "OpenAI alert, part of the monthly amount" });
  const drag = (part: number) => fireEvent.change(slider(), { target: { value: String(part) } });
  const alertBox = () => box("OpenAI alert when left drops to");

  async function openWith(alert: string | null) {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(five(alert))],
      [`${APP}/budgets`]: [answer({ budgets: [] })],
    });
    await open(PAGE);
    return fetch;
  }

  it("writes dollars in the box, and Save saves those", async () => {
    const fetch = await openWith(null);

    drag(20);
    expect(alertBox()).toHaveValue("1.00");
    await pressSave("Budgets");

    expect(bodyOf(fetch, `${APP}/budgets`)).toEqual({ budgets: [{ provider: "openai", alert_amount: "1.00" }] });
  });

  it("follows what's typed in the box, without rewriting it", async () => {
    await openWith(null);

    type("OpenAI alert when left drops to", "2.5");

    expect(slider()).toHaveValue("50");
    expect(alertBox()).toHaveValue("2.5");
  });

  it("saves no alert from its left end", async () => {
    const fetch = await openWith("1.00");

    drag(0);
    expect(alertBox()).toHaveValue("");
    await pressSave("Budgets");

    expect(bodyOf(fetch, `${APP}/budgets`)).toEqual({ budgets: [{ provider: "openai", alert_amount: null }] });
  });

  it("moves for a new monthly amount, and leaves the alert's dollars alone", async () => {
    const fetch = await openWith("1.00");

    type("OpenAI monthly amount", "10");
    expect(slider()).toHaveValue("10");
    expect(alertBox()).toHaveValue("1.00");
    await pressSave("Budgets");

    expect(bodyOf(fetch, `${APP}/budgets`)).toEqual({ budgets: [{ provider: "openai", monthly_amount: "10" }] });
  });

  it("leaves nothing to save once it's back at the saved amount", async () => {
    await openWith("1.00");

    drag(40);
    expect(save("Budgets")).toBeInTheDocument();
    drag(20);

    expect(alertBox()).toHaveValue("1.00");
    expect(save("Budgets")).not.toBeInTheDocument();
  });

  it("clears what Save said about the box it fills", async () => {
    await openWith(null);
    type("OpenAI alert when left drops to", "x");
    await pressSave("Budgets");
    expect(alertBox()).toHaveAttribute("aria-invalid", "true");

    drag(20);

    expect(alertBox()).not.toHaveAttribute("aria-invalid");
  });

  it("isn't there for a viewer", async () => {
    gateway({ "/api/me": [answer(VIEWER)], [APP]: [answer(five("1.00"))] });

    await open(PAGE);

    expect(screen.queryByRole("slider")).not.toBeInTheDocument();
    expect(block("OpenAI").getByText("$1.00")).toBeInTheDocument();
  });

  it("isn't there for a deleted app", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer({ ...five("1.00"), deleted: true })] });

    await open(PAGE);

    expect(screen.queryByRole("slider")).not.toBeInTheDocument();
  });
});

describe("an app's page: what's invalid shows while typing", () => {
  async function openApp(changes: Partial<AppDetails>) {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app(changes))],
      [`${APP}/developers`]: [answer({ developers: [SAM] })],
    });
    await open(PAGE);
    return fetch;
  }
  // Nothing before the pause, then the message at the box.
  async function saysAfterASecond(label: string, message: string) {
    await pass(999);
    expect(messageAt(label)).toBeUndefined();
    await pass(1);
    expect(messageAt(label)).toBe(message);
    expect(screen.getByLabelText(label, { selector: "input" })).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText(label, { selector: "input" })).toHaveAccessibleDescription(message);
  }

  it("says it of the app's name, and not once the saved name is back", async () => {
    await openApp({});

    type("App name", "!!");
    await saysAfterASecond("App name", "an app name needs at least one letter or number");
    type("App name", "Survey chat");

    expect(messageAt("App name")).toBeUndefined();
  });

  it("says it of a developer's new email", async () => {
    await openApp({ developers: [SAM] });

    type("Sam's email", "abc");
    await saysAfterASecond("Sam's email", "must look like name@company.com");
    type("Sam's email", SAM.email);
    await pass();

    expect(messageAt("Sam's email")).toBeUndefined();
  });

  it("says it of a new developer's boxes, only those typed in, and nothing once they're added", async () => {
    await openApp({});

    type("Developer email", "abc");
    await saysAfterASecond("Developer email", "must look like name@company.com");
    expect(messageAt("Developer name")).toBeUndefined();

    type("Developer name", "Sam");
    type("Developer email", SAM.email);
    await press("Add developer");
    await pass(1000);

    expect(screen.getByLabelText("Developer name")).toHaveValue("");
    expect(messageAt("Developer name")).toBeUndefined();
    expect(messageAt("Developer email")).toBeUndefined();
  });

  it("says it of an amount", async () => {
    await openApp({ budgets: BUDGETS });

    type("OpenAI monthly amount", "abc");
    await saysAfterASecond("OpenAI monthly amount", RULE);
    expect(messageAt("OpenAI alert when left drops to")).toBeUndefined();
    type("OpenAI monthly amount", "");
    await saysAfterASecond("OpenAI monthly amount", "amount needed");
  });

  it("asks for a monthly amount that was typed and emptied, where there's no budget yet", async () => {
    await openApp({});

    type("OpenAI alert when left drops to", "5");
    type("OpenAI monthly amount", "20");
    type("OpenAI monthly amount", "");

    await saysAfterASecond("OpenAI monthly amount", "amount needed");
  });

  it("doesn't ask for a monthly amount before its box is reached", async () => {
    await openApp({});

    type("OpenAI alert when left drops to", "5");
    await pass(1000);

    expect(messageAt("OpenAI monthly amount")).toBeUndefined();
  });
});

describe("an app's page asks the gateway while a name or an email is typed", () => {
  const BOXES = [
    ["App name", "/api/apps/check-name", "Comet", { name: "Comet", app_id: 1 }, "app name already taken"],
    [
      "Sam's email",
      "/api/developers/7/check-email",
      "lea@example.com",
      { email: "lea@example.com" },
      "another developer has this email",
    ],
  ] as const;

  async function openWith(check: string, ...replies: Reply[]) {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ developers: [SAM] }))], [check]: replies });
    await open(PAGE);
    return fetch;
  }

  it.each(BOXES)("%s: says it's taken after a second, without Save", async (label, check, typed, sent, problem) => {
    const fetch = await openWith(check, answer({ problem }));

    type(label, typed);
    await pass(999);
    expect(callsTo(fetch, check)).toHaveLength(0);
    expect(messageAt(label)).toBeUndefined();
    await pass(1);

    expect(messageAt(label)).toBe(problem);
    expect(bodyOf(fetch, check)).toEqual(sent);
    type(label, `${typed}x`);
    expect(messageAt(label)).toBeUndefined();
  });

  it.each(BOXES)("%s: says it once when Save is pressed then, and sends nothing", async (label, check, typed, _, problem) => {
    const fetch = await openWith(check, answer({ problem }));
    type(label, typed);
    await pass(1000);
    const calls = fetch.mock.calls.length;

    await press("Save");

    expect(fetch.mock.calls).toHaveLength(calls);
    expect(screen.getAllByText(problem)).toHaveLength(1);
  });

  it.each(BOXES)("%s: ignores an answer about an earlier text", async (label, check, typed, _, problem) => {
    const first = held();
    await openWith(check, first.reply, answer({ problem: null }));

    type(label, typed);
    await pass(1000);
    type(label, `${typed}x`);
    await pass(1000);
    await first.release(answer({ problem }));

    expect(messageAt(label)).toBeUndefined();
  });

  it.each(BOXES)("%s: stays quiet when the gateway can't be asked", async (label, check, typed) => {
    const fetch = await openWith(check, unreachable);

    type(label, typed);
    await pass(1000);

    expect(callsTo(fetch, check)).toHaveLength(1);
    expect(messageAt(label)).toBeUndefined();
  });

  it.each([
    ["App name", "/api/apps/check-name", "!!", "Survey chat"],
    ["Sam's email", "/api/developers/7/check-email", "abc", SAM.email],
  ])("%s: asks nothing while the page complains, or once the saved value is back", async (label, check, wrong, saved) => {
    const fetch = await openWith(check, answer({ problem: null }));

    type(label, wrong);
    await pass(1000);
    type(label, saved);
    await pass(1000);

    expect(callsTo(fetch, check)).toHaveLength(0);
  });

  it("says a new developer is already on the app, whatever the capitals, without asking", async () => {
    const fetch = await openWith("/api/apps/check-name", answer({ problem: null }));
    const calls = fetch.mock.calls.length;

    type("Developer email", " SAM@Example.com ");
    await pass(999);
    expect(messageAt("Developer email")).toBeUndefined();
    await pass(1);

    expect(messageAt("Developer email")).toBe("Sam is already on this app");
    expect(fetch.mock.calls).toHaveLength(calls);
  });
});

describe("an app's page for a viewer", () => {
  it("has each provider's amounts and months as values only", async () => {
    gateway({ "/api/me": [answer(VIEWER)], [APP]: [answer(app({ budgets: BUDGETS }))] });

    await open(PAGE);

    expect(block("OpenAI").getByText("Monthly amount").nextSibling).toHaveTextContent("$50.00");
    expect(block("Anthropic").getByText("Alert when left drops to").nextSibling).toHaveTextContent("No alert");
    expect(block("OpenAI").getByText("$72.15 left")).toBeInTheDocument();
    expect(screen.queryByText(WHEN_IT_COUNTS)).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
  });

  it("lists the developers with their emails, and nothing to press", async () => {
    gateway({ "/api/me": [answer(VIEWER)], [APP]: [answer(app({ developers: [LEA, SAM] }))] });

    await open(PAGE);

    expect(screen.getByRole("row", { name: /Lea/ })).toHaveTextContent("lea@example.com");
    expect(screen.getByRole("row", { name: /Sam/ })).toHaveTextContent("sam@example.com");
    expect(screen.queryByRole("button", { name: /Save|Remove|Add/ })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/email|Developer/)).not.toBeInTheDocument();
  });

  it("says there's no key without telling them to create one", async () => {
    gateway({ "/api/me": [answer(VIEWER)], [APP]: [answer(app({ key: null }))] });

    await open(PAGE);

    expect(screen.getByText("No key yet. The app can't call the gateway without one.")).toBeInTheDocument();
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

describe("a deleted app's page", () => {
  const deleted = app({
    deleted: true,
    key: null,
    cancelled_keys: [CANCELLED],
    budgets: BUDGETS.map(allEnded),
    last_used: "2026-12-20T09:10:00Z",
  });

  it.each([
    ["an admin", ADMIN],
    ["a viewer", VIEWER],
  ])("is to look at only, for %s", async (_, me) => {
    gateway({ "/api/me": [answer(me)], [APP]: [answer(deleted)] });

    await open(PAGE);

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Survey chatDeleted");
    expect(screen.getByText("No working key.")).toBeInTheDocument();
    expect(screen.getByText("gw_old1…")).toBeInTheDocument();
    expect(screen.getByText("No developers.")).toBeInTheDocument();
    // Its newest month has ended too: it gets no more.
    expect(block("OpenAI").getByText(/^Past months/)).toHaveTextContent("From 23 Dec 2026 spent $3.50 of $50.00");
    expect(screen.queryByText(/carries into next month/)).not.toBeInTheDocument();
    expect(screen.queryByText(WHEN_IT_COUNTS)).not.toBeInTheDocument();
    const page = within(document.querySelector<HTMLElement>(".app-page")!);
    expect(page.queryByRole("button")).not.toBeInTheDocument();
    expect(page.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("opens from the Apps list", async () => {
    const row = {
      id: 1, name: "Survey chat", status: "deleted", key_start: null, key_state: "cancelled", developers: 0,
      found_by_developers: [], requests_7d: 0, spent: "3.50", last_used: null,
    };
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer({ price_list: "real", apps: [row] })],
      [APP]: [answer(deleted)],
    });
    await open("/apps");

    await follow("Survey chat key cancelled");
    fireEvent.click(screen.getByRole("tab", { name: "Settings" }));
    await pass();

    expect(screen.getByText("No working key.")).toBeInTheDocument();
  });
});

describe("an app's page that can't be shown", () => {
  it.each([
    ["/apps/99", "/api/apps/99", refused(404, "not_found", "There is no such app")],
    ["/apps/abc", "/api/apps/abc", refused(400, "bad_request", "app_id: Input should be a valid integer")],
    ["/apps/1%2F2", "/api/apps/1%2F2", () => Response.json({ detail: "Not Found" }, { status: 404 })],
    ["/apps/1%2Frename", "/api/apps/1%2Frename", () => Response.json({ detail: "Method Not Allowed" }, { status: 405 })],
  ])("says the app at %s isn't found, with a link to Apps", async (address, path, reply) => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [path]: [reply],
      "/api/apps": [answer({ price_list: "real", apps: [] })],
    });

    await open(address);

    expect(heading("App not found")).toBeInTheDocument();
    expect(whereAmI()).toHaveTextContent("Apps/Not found");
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

const USAGE = `${APP}/usage?timeframe=month`;
const USAGE_PAGE = "/apps/1";
const usage = (changes: Partial<UsageTotals> = {}): UsageReport => ({
  price_list: "real",
  step: "day",
  total: { ...TOTAL, ...changes },
  before: null,
  series: [{ ...TOTAL, ...changes, starts_at: "2026-12-23T00:00:00+05:30" }],
  models: [],
  reasons: [],
});
const tab = (name: string) => screen.getByRole("tab", { name });
async function pickTab(name: string) {
  fireEvent.click(tab(name));
  await pass();
}
const requestsTile = () => screen.getByText("Requests", { selector: ".tile .label" }).nextElementSibling;
/** What "Budget this month" says for this provider. */
const thisMonth = (provider: string) => {
  const card = screen.getByRole("heading", { level: 2, name: "Budget this month" }).closest("section")!;
  return within(card).getByText(provider).textContent;
};
const alertMark = () => document.querySelector<HTMLElement>(".budget-month u");

async function openUsageTab(changes: Partial<AppDetails> = {}, report = usage(), me: object = ADMIN) {
  const fetch = gateway({
    "/api/me": [answer(me)],
    [APP]: [answer(app(changes))],
    [USAGE]: [answer(report)],
  });
  await open(USAGE_PAGE);
  return fetch;
}

describe("an app's page: the two tabs", () => {
  it("opens on Usage, with this app's numbers of 1 month", async () => {
    const fetch = await openUsageTab();

    expect(tab("Usage")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("combobox", { name: "Timeframe" })).toHaveTextContent("1 month");
    expect(callsTo(fetch, USAGE)).toHaveLength(1);
    expect(requestsTile()).toHaveTextContent("648");
    expect(screen.getByRole("img", { name: /^Cost per day/ })).toBeInTheDocument();
    expect(screen.queryByLabelText("App name")).not.toBeInTheDocument();
  });

  it("has the timeframe list as the Usage tab's first row", async () => {
    await openUsageTab();

    const list = screen.getByRole("combobox", { name: "Timeframe" });
    expect(list.closest(".usage")!.firstElementChild!.contains(list)).toBe(true);
  });

  it("opens on Usage from the Apps list", async () => {
    const row = {
      id: 1, name: "Survey chat", status: "active", key_start: null, key_state: "none", developers: 0,
      found_by_developers: [], requests_7d: 3, spent: "0", last_used: null,
    };
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps": [answer({ price_list: "real", apps: [row] })],
      [APP]: [answer(app())],
      [USAGE]: [answer(usage())],
    });
    await open("/apps");

    fireEvent.click(screen.getByRole("link", { name: /Survey chat/ }));
    await pass();

    expect(tab("Usage")).toHaveAttribute("aria-selected", "true");
    expect(requestsTile()).toHaveTextContent("648");
  });

  it("has the tab in the address, keeps the timeframe, and adds no step to Back", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app())], [`${APP}/usage?timeframe=week`]: [answer(usage())] });
    await open(`${USAGE_PAGE}?timeframe=week`);
    const steps = window.history.length;

    await pickTab("Settings");
    expect(window.location.search).toBe("?timeframe=week&tab=settings");
    expect(screen.getByLabelText("App name")).toHaveValue("Survey chat");
    expect(screen.queryByRole("combobox", { name: "Timeframe" })).not.toBeInTheDocument();

    await pickTab("Usage");
    expect(window.location.search).toBe("?timeframe=week");
    expect(screen.getByRole("combobox", { name: "Timeframe" })).toHaveTextContent("1 week");
    expect(window.history.length).toBe(steps);
  });

  it("opens on the tab and the timeframe of its address, as after a reload", async () => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app())] });

    await open(`${USAGE_PAGE}?tab=settings&timeframe=week`);

    expect(tab("Settings")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByLabelText("App name")).toBeInTheDocument();
    // The usage isn't asked for until its tab is looked at.
    expect(callsTo(fetch, `${APP}/usage?timeframe=week`)).toHaveLength(0);
  });

  it("keeps the tab and the timeframe after a change is saved", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), answer(app({ name: "Comet" }))],
      [`${APP}/rename`]: [answer({ id: 1, name: "Comet" })],
    });
    await open(`${USAGE_PAGE}?tab=settings&timeframe=week`);

    type("App name", "Comet");
    await pressSave();

    expect(heading("Comet")).toBeInTheDocument();
    expect(window.location.search).toBe("?tab=settings&timeframe=week");
    expect(tab("Settings")).toHaveAttribute("aria-selected", "true");
  });

  it("asks for another timeframe's usage of this app", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app())],
      [USAGE]: [answer(usage())],
      [`${APP}/usage?timeframe=week`]: [answer(usage({ requests: 12 }))],
    });
    await open(USAGE_PAGE);

    await pickFrom("Timeframe", "1 week");

    expect(requestsTile()).toHaveTextContent("12");
  });

  it("asks for one provider's usage of this app, and leaves the budget as it is", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app({ budgets: BUDGETS }))],
      [USAGE]: [answer(usage())],
      [`${USAGE}&provider=openai`]: [answer(usage({ requests: 12 }))],
    });
    await open(USAGE_PAGE);
    const budget = () => heading("Budget this month")!.closest("section")!.textContent;
    const before = budget();

    await pickFrom("Provider", "OpenAI");

    expect(screen.getByText("Requests", { selector: ".tile .label" }).nextSibling).toHaveTextContent("12");
    expect(window.location.search).toBe("?provider=openai");
    expect(budget()).toBe(before);
  });

  // What "By app" on the Usage page relies on when nothing is picked there.
  it("shows all providers for a link with provider=all, whatever the page remembers", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app())],
      "/api/apps": [unreachable],
      [USAGE]: [answer(usage())],
      [`${USAGE}&provider=openai`]: [answer(usage({ requests: 12 }))],
    });
    await open(USAGE_PAGE);
    await pickFrom("Provider", "OpenAI");
    await followInMenu("Apps");

    await act(async () => {
      history.pushState(null, "", `${USAGE_PAGE}?timeframe=month&provider=all`);
      dispatchEvent(new PopStateEvent("popstate"));
    });
    await pass();

    expect(screen.getByRole("combobox", { name: "Provider" })).toHaveTextContent("All providers");
    expect(callsTo(fetch, USAGE)).toHaveLength(2);
    expect(callsTo(fetch, `${USAGE}&provider=openai`)).toHaveLength(1);
  });

  it("still has Settings when the usage can't be loaded", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app({ budgets: BUDGETS }))], [USAGE]: [unreachable] });
    await open(USAGE_PAGE);
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    expect(heading("Budget this month")).toBeInTheDocument();

    await pickTab("Settings");

    expect(screen.getByLabelText("App name")).toHaveValue("Survey chat");
  });

  it("shows a viewer both tabs, with nothing to change on either", async () => {
    await openUsageTab({ budgets: BUDGETS }, usage(), VIEWER);
    expect(requestsTile()).toHaveTextContent("648");
    const page = within(document.querySelector<HTMLElement>(".app-page")!);
    expect(page.queryByRole("textbox")).not.toBeInTheDocument();
    expect(page.queryByRole("button")).not.toBeInTheDocument();

    await pickTab("Settings");

    expect(heading("Details")).toBeInTheDocument();
    for (const control of ["textbox", "button", "combobox", "slider"]) {
      expect(page.queryByRole(control)).not.toBeInTheDocument();
    }
  });

  it("has both tabs for a deleted app", async () => {
    await openUsageTab({ deleted: true, key: null, budgets: BUDGETS.map(allEnded) });
    expect(requestsTile()).toHaveTextContent("648");
    expect(thisMonth("OpenAI")).toContain("$3.50 spent");

    await pickTab("Settings");

    expect(screen.getByText("No working key.")).toBeInTheDocument();
  });
});

describe("an app's page: budget this month", () => {
  it("shows each provider's money left, spent and reserved, and where the alert is", async () => {
    await openUsageTab({ budgets: [budget(), budget({ provider: "anthropic", alert_amount: null })] });

    expect(thisMonth("OpenAI")).toBe("OpenAI$72.15 left · $3.50 spent · $1.10 reserved · alert at $10.00");
    expect(thisMonth("Anthropic")).toContain("no alert");
    expect(thisMonth("Northwind AI")).toBe("Northwind AINo budget");
  });

  it("marks the alert on the bar", async () => {
    // $10 of a bar of $75.65: what's left and what's spent, which is more than the monthly amount.
    await openUsageTab({ budgets: [budget()] });

    expect(parseFloat(alertMark()!.style.left)).toBeCloseTo((10 / 75.65) * 100);
  });

  it("has no mark without an alert", async () => {
    await openUsageTab({ budgets: [budget({ alert_amount: null })] });

    expect(alertMark()).not.toBeInTheDocument();
  });

  it("shows four decimals for what was spent under 10 cents", async () => {
    const months = [{ starts_on: "2026-12-23", added: "5.00", spent: "0.09575", ended: false }];
    await openUsageTab({ budgets: [budget({ months })] });

    expect(thisMonth("OpenAI")).toContain("$0.0958 spent");
  });

  it("says nothing was spent this month when the budget's newest month is long over", async () => {
    await openUsageTab({ budgets: [allEnded(budget())] });

    expect(thisMonth("OpenAI")).toContain("$0.00 spent");
  });

  it("draws nothing of an ended month's spending as spent", async () => {
    const months = [{ starts_on: "2026-10-23", added: "100.00", spent: "80.00", ended: true }];
    const stopped = budget({ monthly_amount: "0.00", alert_amount: null, left: "20.00", reserved: "0.00", months });
    await openUsageTab({ budgets: [stopped] });

    expect(thisMonth("OpenAI")).toContain("$20.00 left · $0.00 spent");
    // All of the bar is what's left.
    expect(document.querySelector<HTMLElement>(".budget-month .bar i")!.style.width).toBe("100%");
  });

  it("is there when the timeframe has no usage", async () => {
    await openUsageTab({ budgets: BUDGETS }, usage({ requests: 0 }));

    expect(heading("No usage in this timeframe")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Timeframe" })).toBeInTheDocument();
    expect(thisMonth("OpenAI")).toContain("$72.15 left");
  });
});

describe("an app's page: limits", () => {
  const LIMITS_PATH = `${APP}/limits`;
  const saved = { requests_per_minute: 30, tokens_per_minute: 60000, max_running: 5 };

  it("shows the three, says they apply straight away, and has no Save before a change", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app())] });

    await open(PAGE);

    expect(box("Requests per minute")).toHaveValue("60");
    expect(box("Tokens per minute")).toHaveValue("60000");
    expect(box("Most running at once")).toHaveValue("5");
    expect(screen.getByText("Applies straight away. Requests over a limit are refused.")).toBeInTheDocument();
    expect(save("Limits")).not.toBeInTheDocument();
  });

  it("sends only what was changed, says it's saved and shows what the gateway now has", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), answer(app({ limits: { ...saved, max_running: 2 } }))],
      [LIMITS_PATH]: [answer(saved)],
    });
    await open(PAGE);

    type("Requests per minute", "30");
    await pressSave("Limits");

    expect(bodyOf(fetch, LIMITS_PATH)).toEqual({ requests_per_minute: 30 });
    expect(popUps()).toHaveTextContent("Limits saved · logged in the audit");
    expect(box("Requests per minute")).toHaveValue("30");
    // Another admin's change of a box that wasn't edited shows.
    expect(box("Most running at once")).toHaveValue("2");
    expect(save("Limits")).not.toBeInTheDocument();
  });

  it("has no Save once the saved number is typed back", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app())] });
    await open(PAGE);

    type("Requests per minute", "30");
    type("Requests per minute", " 60 ");

    expect(box("Requests per minute")).toHaveValue("60");
    expect(save("Limits")).not.toBeInTheDocument();
  });

  it("keeps an undo that was typed while the change was being saved", async () => {
    const saving = held();
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), answer(app({ limits: saved }))],
      [LIMITS_PATH]: [saving.reply],
    });
    await open(PAGE);

    type("Requests per minute", "30");
    await pressSave("Limits");
    type("Requests per minute", "60");
    await saving.release(answer(saved));

    expect(box("Requests per minute")).toHaveValue("60");
    expect(save("Limits")).toBeInTheDocument();
  });

  it.each([
    ["0", "must be a whole number, 1 or more"],
    ["1.5", "must be a whole number, 1 or more"],
    ["", "must be a whole number, 1 or more"],
    ["2147483648", "must be at most 2,147,483,647"],
  ])("says by the box what is wrong with %j, and sends nothing", async (typed, message) => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [APP]: [answer(app())] });
    await open(PAGE);

    type("Tokens per minute", typed);
    await pressSave("Limits");

    expect(box("Tokens per minute")).toHaveAccessibleDescription(message);
    expect(box("Tokens per minute")).toHaveFocus();
    expect(callsTo(fetch, LIMITS_PATH)).toHaveLength(0);
  });

  it("pops up what the gateway refuses, and keeps what was typed", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app())],
      [LIMITS_PATH]: [refused(409, "out_of_date", "This app was deleted")],
    });
    await open(PAGE);

    type("Requests per minute", "30");
    await pressSave("Limits");

    expect(popUps()).toHaveTextContent("This app was deleted");
    expect(box("Requests per minute")).toHaveValue("30");
  });

  it.each([
    ["a viewer", VIEWER, false],
    ["an admin on a deleted app", ADMIN, true],
  ])("shows %s the values only", async (_who, me, deleted) => {
    gateway({ "/api/me": [answer(me)], [APP]: [answer(app({ deleted }))] });

    await open(PAGE);

    expect(inSection("Limits").getByText("60,000")).toBeInTheDocument();
    expect(inSection("Limits").queryByRole("textbox")).not.toBeInTheDocument();
    expect(save("Limits")).not.toBeInTheDocument();
  });
});

describe("an app's page: default model", () => {
  const picker = () => screen.getByRole("button", { name: /^Default model: |^Default model$/ });
  const options = () => screen.getAllByRole("option").map((option) => option.textContent);
  async function openList() {
    fireEvent.click(picker());
    await pass(50);
  }
  async function opened(page = app(), me = ADMIN, more: Record<string, Reply[]> = {}) {
    const fetch = gateway({ "/api/me": [answer(me)], [APP]: [answer(page)], ...more });
    await open(PAGE);
    return fetch;
  }

  it("lists the gateway's models behind their providers' icons, Northwind's as fake", async () => {
    await opened();
    expect(picker()).toHaveTextContent("Ogpt-6-luna");
    expect(save("Default model")).not.toBeInTheDocument();

    await openList();

    expect(options()).toEqual(["Ogpt-6-luna", "Aclaude-haiku-5-5", "Nnorthwind-1Fake"]);
    expect(screen.getByRole("combobox", { name: "Search models" })).toBeInTheDocument();
  });

  it("narrows the list to what's typed, a provider's name too", async () => {
    await opened();
    await openList();

    fireEvent.input(screen.getByRole("combobox", { name: "Search models" }), { target: { value: "anthro" } });
    await pass(50);

    expect(options()).toEqual(["Aclaude-haiku-5-5"]);
  });

  it("saves the model that was picked with the keyboard", async () => {
    const saved = app({ default_model: "claude-haiku-5-5" });
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [APP]: [answer(app()), answer(saved)],
      [`${APP}/default-model`]: [answer({ default_model: "claude-haiku-5-5" })],
    });
    await open(PAGE);
    await openList();
    const box = screen.getByRole("combobox", { name: "Search models" });

    fireEvent.keyDown(box, { key: "ArrowDown" });
    fireEvent.keyDown(box, { key: "Enter" });
    await pass(50);
    expect(picker()).toHaveTextContent("claude-haiku-5-5");
    await pressSave("Default model");

    expect(bodyOf(fetch, `${APP}/default-model`)).toEqual({ model: "claude-haiku-5-5" });
    expect(popUps()).toHaveTextContent("Saved · logged in the audit");
    expect(picker()).toHaveTextContent("claude-haiku-5-5");
    expect(save("Default model")).not.toBeInTheDocument();
  });

  async function pickModel(name: RegExp) {
    Element.prototype.scrollTo = () => {}; // jsdom can't, and the list does it when it opens again
    await openList();
    fireEvent.click(screen.getByRole("option", { name }));
    await pass(50);
  }

  it("follows another admin's change once the saved model is picked again", async () => {
    await opened(app(), ADMIN, {
      [APP]: [answer(app()), answer(app({ default_model: "northwind-1" }))],
      [`${APP}/limits`]: [answer({})],
    });
    await pickModel(/claude/);
    await pickModel(/luna/);

    type("Requests per minute", "70");
    await pressSave("Limits"); // which loads the page again

    expect(picker()).toHaveTextContent("northwind-1");
    expect(save("Default model")).not.toBeInTheDocument();
  });

  it("keeps the old model picked again while another is being saved", async () => {
    const saving = held();
    await opened(app(), ADMIN, {
      [APP]: [answer(app()), answer(app({ default_model: "claude-haiku-5-5" }))],
      [`${APP}/default-model`]: [saving.reply],
    });
    await pickModel(/claude/);
    await pressSave("Default model");

    await pickModel(/luna/);
    await saving.release(answer({ default_model: "claude-haiku-5-5" }));
    await pass();

    expect(picker()).toHaveTextContent("gpt-6-luna");
    expect(save("Default model")).toBeInTheDocument();
  });

  it("marks a default that has left the gateway's settings, and lets another be picked", async () => {
    await opened(app({ default_model: "gpt-old" }));

    expect(inSection("Default model").getByRole("alert")).toHaveTextContent(
      "gpt-old is no longer in the gateway's settings. A request that names no model is refused."
    );
    expect(picker()).toHaveTextContent("gpt-old");
    await openList();
    expect(options()).toHaveLength(3);
  });

  it("shows a viewer the model, without a list or a button", async () => {
    await opened(app(), VIEWER);

    expect(inSection("Default model").getByText("gpt-6-luna")).toBeInTheDocument();
    expect(inSection("Default model").queryByRole("button")).not.toBeInTheDocument();
  });

  it("keeps the saved name and offers to try again when the models can't be loaded", async () => {
    const fetch = await opened(app(), ADMIN, {
      "/api/models": [unreachable, answer({ models: [{ name: "gpt-6-luna", provider: "openai" }], default: "" })],
    });
    expect(inSection("Default model").getByText("gpt-6-luna")).toBeInTheDocument();

    fireEvent.click(inSection("Default model").getByRole("button", { name: "Try again" }));
    await pass();

    expect(callsTo(fetch, "/api/models")).toHaveLength(2);
    expect(picker()).toBeInTheDocument();
  });
});
