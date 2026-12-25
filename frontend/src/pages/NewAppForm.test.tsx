import { act, fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  ADMIN,
  answer,
  callsTo,
  fakeTimersForEachTest,
  follow,
  gateway,
  held,
  open,
  pass,
  popUps,
  press,
  refused,
  type,
  unreachable,
} from "../test-gateway";

const LIST = { price_list: "real", apps: [] };
const PROVIDERS = ["OpenAI", "Anthropic", "Northwind AI"];
const SAVED = { "POST /api/apps": [answer({ id: 7, name: "Pilot" })] };

fakeTimersForEachTest();

const form = () => screen.getByRole("dialog", { name: "New app" });
const noForm = () => expect(screen.queryByRole("dialog", { name: "New app" })).not.toBeInTheDocument();
const boxes = (label: string) => within(form()).getAllByLabelText<HTMLInputElement>(label, { selector: "input" });
const box = (label: string) => boxes(label)[0];
const fill = (element: HTMLElement, value: string) => fireEvent.change(element, { target: { value } });

async function openForm(replies: Parameters<typeof gateway>[0] = {}) {
  const fetch = gateway({ "/api/me": [answer(ADMIN)], "/api/apps": [answer(LIST)], ...replies });
  await open("/apps");
  await pressNewApp();
  return fetch;
}

// With no apps yet there's a button in the page's head and one in the empty box.
async function pressNewApp() {
  fireEvent.click(screen.getAllByRole("button", { name: "New app" })[0]);
  await pass();
}

// The answer to "Close without saving?". The form behind it has a Cancel of its own.
async function answerTheQuestion(name: "Confirm" | "Cancel") {
  fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name }));
  await pass(500);
}

function fillIn() {
  type("Name", " Pilot ");
  type("Developer name", "Sam");
  type("Developer email", "sam@example.com");
  for (const provider of PROVIDERS) {
    type(`${provider} monthly amount`, "20");
  }
}

// The box is marked as wrong, with the message under it.
const describes = (label: string, message: string) => {
  expect(box(label)).toHaveAttribute("aria-invalid", "true");
  expect(box(label).closest('[data-slot="field"]')).toHaveTextContent(message);
};

async function save() {
  await press("Save app");
}

// The boxes close with a short delay.
async function pressEscape() {
  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  await pass(500);
}

describe("the New app form", () => {
  it("starts empty, with the limits filled in", async () => {
    await openForm();

    expect(form()).toHaveAccessibleDescription(
      "Register an app that already exists. You'll create its key on the app's page."
    );
    expect(box("Name")).toHaveValue("");
    for (const provider of PROVIDERS) {
      expect(box(`${provider} monthly amount`)).toHaveValue("");
      expect(box(`${provider} alert when left drops to`)).toHaveValue("");
    }
    expect(box("Requests per minute")).toHaveValue("60");
    expect(box("Tokens per minute")).toHaveValue("60000");
    expect(box("Most running at once")).toHaveValue("5");
  });

  it("sends two developers and every budget, then opens the new app's page", async () => {
    const fetch = await openForm(SAVED);
    fillIn();
    fireEvent.click(screen.getByRole("button", { name: "+ Add another developer" }));
    fill(boxes("Developer name")[1], "Lea");
    fill(boxes("Developer email")[1], " lea@example.com ");
    fireEvent.click(screen.getByRole("button", { name: "+ Add another developer" })); // left empty
    type("OpenAI alert when left drops to", "2.50");
    type("Northwind AI monthly amount", "0");
    type("Most running at once", "8");

    await save();
    await pass(500);

    const sent = fetch.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse(String(sent[1]!.body))).toEqual({
      name: "Pilot",
      developers: [
        { name: "Sam", email: "sam@example.com" },
        { name: "Lea", email: "lea@example.com" },
      ],
      budgets: [
        { provider: "openai", monthly_amount: "20", alert_amount: "2.50" },
        { provider: "anthropic", monthly_amount: "20", alert_amount: null },
        { provider: "northwind", monthly_amount: "0", alert_amount: null },
      ],
      requests_per_minute: 60,
      tokens_per_minute: 60000,
      max_running: 8,
    });
    expect(window.location.pathname).toBe("/apps/7");
    expect(window.location.search).toBe("?tab=settings"); // where its key is made
    expect(popUps()).toHaveTextContent("App saved. Next: create its key.");
    noForm();
  });

  it("says at each box what is missing, and sends nothing", async () => {
    const fetch = await openForm(SAVED);

    await save();

    describes("Name", "name needed");
    describes("Developer name", "at least one developer is needed");
    for (const provider of PROVIDERS) {
      describes(`${provider} monthly amount`, "amount needed");
    }
    expect(box("OpenAI alert when left drops to")).not.toHaveAttribute("aria-invalid", "true");
    expect(box("Name")).toHaveFocus();
    expect(callsTo(fetch, "/api/apps").filter(([, init]) => init?.method === "POST")).toHaveLength(0);
  });

  const amountRule = "must be dollars from 0 to 1,000,000, with at most 2 decimals, like 50.00";

  it.each([
    ["Name", "!!!", "an app name needs at least one letter or number"],
    ["OpenAI monthly amount", "-1", amountRule],
    ["Anthropic monthly amount", "1.005", amountRule],
    ["Northwind AI monthly amount", "1000001", amountRule],
    ["OpenAI alert when left drops to", "ten", amountRule],
    ["Developer email", "", "email needed"],
    ["Developer name", " ", "name needed"],
    ["Requests per minute", "0", "must be a whole number, 1 or more"],
    ["Tokens per minute", "", "must be a whole number, 1 or more"],
    ["Most running at once", "2147483648", "must be at most 2,147,483,647"],
    ["Name", "a".repeat(255), "must be at most 254 characters"],
    ["Developer name", "a".repeat(255), "must be at most 254 characters"],
    ["Developer email", `${"a".repeat(243)}@example.com`, "must be at most 254 characters"],
  ])("refuses %s of %j", async (label, value, message) => {
    await openForm(SAVED);
    fillIn();
    type(label, value);

    await save();

    describes(label, message);
    expect(form()).toBeInTheDocument();
  });

  it("takes the longest name and the largest limit the gateway takes", async () => {
    await openForm(SAVED);
    fillIn();
    type("Name", "😀".repeat(253) + "a"); // 254 characters, as the gateway counts them
    type("Tokens per minute", "2147483647");

    await save();

    expect(window.location.pathname).toBe("/apps/7");
  });

  it("does not pull the admin to the new app's page after they left the Apps page", async () => {
    const answerLater = held();
    await openForm({ "POST /api/apps": [answerLater.reply] });
    fillIn();
    await save();

    await follow("Usage"); // as the browser's Back button would
    await answerLater.release(answer({ id: 7, name: "Pilot" }));
    await pass(500);

    expect(window.location.pathname).toBe("/usage");
    expect(popUps()).toHaveTextContent("App saved.");
  });

  it("refuses one email on two rows", async () => {
    await openForm(SAVED);
    fillIn();
    fireEvent.click(screen.getByRole("button", { name: "+ Add another developer" }));
    expect(boxes("Developer name")[1]).toHaveFocus();
    fill(boxes("Developer name")[1], "Lea");
    fill(boxes("Developer email")[1], "SAM@example.com");

    await save();

    expect(boxes("Developer email")[1].closest('[data-slot="field"]')).toHaveTextContent(
      "the same email is there twice"
    );
  });

  it("says at the second developer's email that it isn't one, and sends nothing", async () => {
    const fetch = await openForm(SAVED);
    fillIn();
    fireEvent.click(screen.getByRole("button", { name: "+ Add another developer" }));
    fill(boxes("Developer name")[1], "Lea");
    fill(boxes("Developer email")[1], "lea@example");

    await save();

    expect(boxes("Developer email")[1]).toHaveAttribute("aria-invalid", "true");
    expect(boxes("Developer email")[1].closest('[data-slot="field"]')).toHaveTextContent(
      "must look like name@company.com"
    );
    expect(box("Developer email")).not.toHaveAttribute("aria-invalid", "true");
    expect(callsTo(fetch, "/api/apps").filter(([, init]) => init?.method === "POST")).toHaveLength(0);
  });

  const isFine = (element: HTMLElement) => {
    expect(element).not.toHaveAttribute("aria-invalid", "true");
    expect(element.closest('[data-slot="field"]')).not.toHaveTextContent(/needed|twice|must|taken/);
  };

  // Typing goes into the box that has the cursor.
  const typeInto = (element: HTMLElement, value: string) => {
    act(() => element.focus());
    fill(element, value);
  };

  it("takes away the message of the box typed in, and only that one", async () => {
    await openForm(SAVED);
    await save();

    typeInto(box("OpenAI monthly amount"), "2");

    isFine(box("OpenAI monthly amount"));
    describes("Name", "name needed");
    describes("Developer name", "at least one developer is needed");
    describes("Anthropic monthly amount", "amount needed");
    expect(box("OpenAI monthly amount")).toHaveFocus(); // not pulled to the name, which is still wrong
  });

  it("shows the message again on Save when what was typed is still wrong", async () => {
    await openForm(SAVED);
    fillIn();
    type("Developer email", "");
    await save();

    typeInto(box("Developer email"), "sam");
    isFine(box("Developer email"));
    await save();

    describes("Developer email", "must look like name@company.com");
  });

  it.each([0, 1])("takes away 'twice' when the email on row %i is changed", async (row) => {
    await openForm(SAVED);
    fillIn();
    fireEvent.click(screen.getByRole("button", { name: "+ Add another developer" }));
    fill(boxes("Developer name")[1], "Lea");
    fill(boxes("Developer email")[1], "SAM@example.com");
    await save();

    typeInto(boxes("Developer email")[row], "lea@example.com");

    isFine(boxes("Developer email")[1]);
    expect(boxes("Developer email")[row]).toHaveFocus();
  });

  it("keeps 'twice' when a third developer's email is typed", async () => {
    await openForm(SAVED);
    fillIn();
    for (const email of ["sam@example.com", "kim@example.com"]) {
      fireEvent.click(screen.getByRole("button", { name: "+ Add another developer" }));
      fill(boxes("Developer name").at(-1)!, "Lea");
      fill(boxes("Developer email").at(-1)!, email);
    }
    await save();

    typeInto(boxes("Developer email")[2], "ann@example.com");

    expect(boxes("Developer email")[1].closest('[data-slot="field"]')).toHaveTextContent(
      "the same email is there twice"
    );
  });

  it("takes away the message about the whole form on any typing", async () => {
    await openForm({ "POST /api/apps": [refused(400, "bad_request", "name: can't contain invisible characters")] });
    fillIn();
    await save();

    typeInto(box("Tokens per minute"), "100");

    expect(within(form()).queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows a taken name at the name, and keeps what was typed", async () => {
    await openForm({ "POST /api/apps": [refused(409, "already_taken", "app name already taken")] });
    fillIn();

    await save();

    describes("Name", "app name already taken");
    expect(box("Name")).toHaveFocus();
    expect(box("Name")).toHaveValue(" Pilot ");
    expect(box("OpenAI monthly amount")).toHaveValue("20");
  });

  it("shows any other refusal at the bottom, and keeps what was typed", async () => {
    await openForm({ "POST /api/apps": [refused(400, "bad_request", "name: can't contain invisible characters")] });
    fillIn();

    await save();

    const message = within(form()).getByRole("alert");
    expect(message).toHaveTextContent("name: can't contain invisible characters");
    // Beside Save app, which stays in view however far the form is scrolled.
    expect(message.parentElement).toContainElement(screen.getByRole("button", { name: "Save app" }));
    expect(box("Developer name")).toHaveValue("Sam");
    expect(screen.getByRole("button", { name: "Save app" })).toBeEnabled();
  });

  it("makes one app when Save app is pressed twice", async () => {
    const answerLater = held();
    const fetch = await openForm({ "POST /api/apps": [answerLater.reply] });
    fillIn();

    await save();
    await save();

    expect(fetch.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    await pressEscape(); // not while saving
    expect(form()).toBeInTheDocument();
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    await answerLater.release(answer({ id: 7, name: "Pilot" }));
    await pass(500);
    expect(window.location.pathname).toBe("/apps/7");
  });

  // Each box with a message, and the message.
  const messages = () =>
    within(form())
      .queryAllByRole<HTMLInputElement>("textbox")
      .filter((element) => element.getAttribute("aria-invalid") === "true")
      .map((element) => [element.name, element.closest('[data-slot="field"]')!.querySelector('[data-slot="field-error"]')!.textContent]);

  it.each([
    ["Name", "!", "name", "an app name needs at least one letter or number"],
    ["Developer name", "a".repeat(255), "developer-0-name", "must be at most 254 characters"],
    ["Developer email", "abc", "developer-0-email", "must look like name@company.com"],
    ["OpenAI monthly amount", "abc", "openai-monthly", "must be dollars from 0 to 1,000,000, with at most 2 decimals, like 50.00"],
    ["Requests per minute", "0", "requests_per_minute", "must be a whole number, 1 or more"],
  ])("says at %s a second after typing %j, and only there", async (label, typed, name, message) => {
    await openForm();

    fill(box(label), typed);
    await pass(999);
    expect(messages()).toEqual([]);
    await pass(1);
    expect(messages()).toEqual([[name, message]]);

    fill(box(label), "7");
    expect(messages()).toEqual([]);
  });

  it("says an emptied box is needed, and an email that's there twice, at the second row", async () => {
    await openForm();
    fireEvent.click(screen.getByRole("button", { name: "+ Add another developer" }));

    fill(box("Name"), "P");
    fill(box("Name"), "");
    fill(box("Developer email"), "sam@example.com");
    fill(boxes("Developer email")[1], "SAM@example.com");
    await pass(1000);

    expect(messages()).toEqual([
      ["name", "name needed"],
      ["developer-1-email", "the same email is there twice"],
    ]);
  });

  it("says at a developer's emptied email that one is needed, when the name wasn't reached", async () => {
    await openForm();

    fill(box("Developer email"), "a");
    fill(box("Developer email"), "");
    await pass(1000);

    expect(messages()).toEqual([["developer-0-email", "at least one developer is needed"]]);
  });

  it("keeps the gateway's refusal while another box is typed in", async () => {
    await openForm({ "POST /api/apps": [refused(409, "already_taken", "already taken")] });
    fillIn();
    await save();

    fill(box("Developer name"), "Kim");
    await pass(1000);

    expect(messages()).toEqual([["name", "already taken"]]);
  });

  it("says nothing of an earlier try when it's opened again", async () => {
    await openForm();
    fill(box("Developer email"), "abc");

    await press("Cancel");
    await pass(500);
    await pressNewApp();
    await pass(1000);

    expect(messages()).toEqual([]);
  });

  it("starts empty again after Cancel", async () => {
    await openForm();
    fillIn();

    await press("Cancel");
    await pass(500);
    noForm();
    await pressNewApp();

    expect(box("Name")).toHaveValue("");
    expect(box("OpenAI monthly amount")).toHaveValue("");
  });

  it("closes on Escape straight away when nothing was typed", async () => {
    await openForm();

    await pressEscape();

    noForm();
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("asks on Escape before a filled-in form is lost", async () => {
    await openForm();
    type("Name", "Pilot");

    await pressEscape();
    expect(screen.getByRole("alertdialog")).toHaveTextContent("Close without saving?");
    await answerTheQuestion("Cancel");
    expect(box("Name")).toHaveValue("Pilot");

    await pressEscape();
    await answerTheQuestion("Confirm");
    noForm();
  });
});

describe("the New app form asks the gateway about the name while it's typed", () => {
  const CHECK = "/api/apps/check-name";
  const TAKEN = "app name already taken";
  const taken = answer({ problem: TAKEN });
  const message = () => box("Name").closest('[data-slot="field"]')!.querySelector('[data-slot="field-error"]');

  it("says a name is taken a second after typing stops, without Save, and not once typing goes on", async () => {
    const fetch = await openForm({ [CHECK]: [taken] });

    type("Name", " Pilot ");
    await pass(999);
    expect(callsTo(fetch, CHECK)).toHaveLength(0);
    expect(message()).toBeNull();
    await pass(1);

    describes("Name", TAKEN);
    expect(JSON.parse(String(callsTo(fetch, CHECK)[0][1]?.body))).toEqual({ name: "Pilot", app_id: null });
    type("Name", "Pilot2");
    expect(message()).toBeNull();
  });

  it("ignores an answer about an earlier name", async () => {
    const first = held();
    await openForm({ [CHECK]: [first.reply, answer({ problem: null })] });

    type("Name", "Pilot");
    await pass(1000);
    type("Name", "Rocket");
    await pass(1000);
    await first.release(taken);

    expect(message()).toBeNull();
  });

  it("stays quiet when the gateway can't be asked", async () => {
    const fetch = await openForm({ [CHECK]: [unreachable] });

    type("Name", "Pilot");
    await pass(1000);

    expect(callsTo(fetch, CHECK)).toHaveLength(1);
    expect(message()).toBeNull();
    expect(screen.queryByRole("region", { name: "Notifications" })).not.toBeInTheDocument();
  });

  it("asks nothing while the page's own check complains", async () => {
    const fetch = await openForm();

    type("Name", "!!");
    await pass(1000);

    expect(callsTo(fetch, CHECK)).toHaveLength(0);
  });

  it("marks a name known to be taken at Save, sends nothing, and says it once", async () => {
    const fetch = await openForm({ ...SAVED, [CHECK]: [taken] });
    fillIn();
    await pass(1000);
    act(() => box("Developer name").focus());

    await save();

    expect(box("Name")).toHaveFocus();
    describes("Name", TAKEN);
    expect(within(form()).getAllByText(TAKEN)).toHaveLength(1);
    expect(fetch.mock.calls.filter(([to, init]) => to === "/api/apps" && init?.method === "POST")).toHaveLength(0);
  });

  it("doesn't ask about a name that's being saved", async () => {
    const saving = held();
    const fetch = await openForm({ "POST /api/apps": [saving.reply], [CHECK]: [taken] });
    fillIn();

    await save();
    await pass(1000);

    expect(callsTo(fetch, CHECK)).toHaveLength(0);
  });
});

describe("the New app form's alert slider", () => {
  const slider = () => within(form()).getByRole("slider", { name: "OpenAI alert, part of the monthly amount" });
  const drag = (part: number) => fireEvent.change(slider(), { target: { value: String(part) } });
  const sentAlert = (fetch: ReturnType<typeof gateway>) =>
    JSON.parse(String(fetch.mock.calls.find(([, init]) => init?.method === "POST")![1]!.body)).budgets[0]
      .alert_amount;

  it("can't be moved before there's a monthly amount", async () => {
    await openForm();

    expect(slider()).toBeDisabled();
    type("OpenAI monthly amount", "5");

    expect(slider()).toBeEnabled();
  });

  it("writes the dollars that are then saved", async () => {
    const fetch = await openForm(SAVED);
    fillIn();

    drag(25);
    expect(box("OpenAI alert when left drops to")).toHaveValue("5.00");
    await save();

    expect(sentAlert(fetch)).toBe("5.00");
  });

  it("follows what's typed in the box", async () => {
    await openForm();
    type("OpenAI monthly amount", "5");

    type("OpenAI alert when left drops to", "2.50");

    expect(slider()).toHaveValue("50");
  });

  it("saves no alert from its left end", async () => {
    const fetch = await openForm(SAVED);
    fillIn();
    type("OpenAI alert when left drops to", "2");

    drag(0);
    await save();

    expect(sentAlert(fetch)).toBeNull();
  });

  it("clears what Save said about the box it fills", async () => {
    await openForm();
    fillIn();
    type("Name", "");
    type("OpenAI alert when left drops to", "x");
    await save();
    expect(box("OpenAI alert when left drops to")).toHaveAttribute("aria-invalid", "true");

    drag(25);

    expect(box("OpenAI alert when left drops to")).not.toHaveAttribute("aria-invalid");
  });

  it("counts as something typed, so closing asks first", async () => {
    await openForm();
    type("OpenAI monthly amount", "5");
    drag(20);
    type("OpenAI monthly amount", "");

    await pressEscape();

    expect(screen.getByRole("alertdialog")).toHaveTextContent("Close without saving?");
  });
});
