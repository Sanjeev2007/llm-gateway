import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  confirmWith,
  fakeTimersForEachTest,
  gateway,
  held,
  open,
  pass,
  popUps,
  press,
  refused,
  unreachable,
} from "../test-gateway";

const LIST = "/api/providers";
const DOWN = "/api/providers/openai/down";
const UP = "/api/providers/openai/up";
const MODE = "/api/providers/northwind/mode";

const openai = (is_down = false) => ({ name: "openai", label: "OpenAI", is_down, models: ["gpt-6-luna"], mode: null });
const anthropic = (is_down = false) => ({
  name: "anthropic",
  label: "Anthropic",
  is_down,
  models: ["claude-haiku-5-5"],
  mode: null,
});
const northwind = (mode = "normal") => ({
  name: "northwind",
  label: "Northwind AI",
  is_down: false,
  models: ["northwind-1"],
  mode,
});
const providers = (openaiDown = false, anthropicDown = false, mode = "normal") =>
  answer({ providers: [openai(openaiDown), anthropic(anthropicDown), northwind(mode)] });

const states = () => [...document.querySelectorAll(".providers li")].map((row) => row.textContent);
const button = (name: string) => screen.getByRole("button", { name });
const pick = () => screen.getByRole("combobox", { name: "Northwind AI mode" });

async function choose(mode: string) {
  fireEvent.click(pick());
  await pass();
  fireEvent.click(screen.getByRole("option", { name: mode }));
  await pass();
}

fakeTimersForEachTest();

describe("the Providers page", () => {
  it("shows each real provider up or down with its models, and the fake provider", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [providers(false, true, "slow")] });

    await open("/providers");

    expect(states()).toEqual(["OOpenAI Upgpt-6-lunaMark down", "AAnthropic Downclaude-haiku-5-5Mark up"]);
    expect(pick()).toHaveTextContent("Slow");
    expect(screen.getByText(/For testing/)).toHaveTextContent(
      "Model northwind-1. For testing. Goes back to normal after a restart."
    );
  });

  it("asks again when an alert's link is followed on the page", async () => {
    const down = { key: "provider_down:openai", kind: "provider_down", provider: "openai" };
    gateway({
      "/api/me": [answer(ADMIN)],
      [LIST]: [providers(), providers(true)],
      "/api/alerts": [answer({ alerts: [down], more: 0 })],
    });
    await open("/providers");

    await press("Notifications, 1 alert");
    await pass(50);
    fireEvent.click(screen.getByRole("link", { name: /^OpenAI is marked down/ }));
    await pass(500);

    expect(states()[0]).toContain("OpenAI Down");
  });

  it("asks before marking a provider down, and only Confirm does it", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [LIST]: [providers(), providers(true)],
      [DOWN]: [answer(openai(true))],
    });
    await open("/providers");

    fireEvent.click(screen.getAllByRole("button", { name: "Mark down" })[0]);
    await pass();
    expect(screen.getByRole("alertdialog", { name: "Mark OpenAI down?" })).toHaveAccessibleDescription(
      "Requests to OpenAI will go to Anthropic, and be charged to that budget, until you mark it up."
    );
    await confirmWith("Cancel");
    expect(callsTo(fetch, DOWN)).toHaveLength(0);

    fireEvent.click(screen.getAllByRole("button", { name: "Mark down" })[0]);
    await pass();
    await confirmWith("Confirm");

    expect(callsTo(fetch, DOWN)).toHaveLength(1);
    expect(popUps()).toHaveTextContent("OpenAI marked down");
    expect(states()[0]).toContain("Down");
  });

  it("marks a provider up straight away, once however often it's pressed", async () => {
    const saving = held();
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [LIST]: [providers(true), providers()],
      [UP]: [saving.reply],
    });
    await open("/providers");

    await press("Mark up");
    fireEvent.click(button("Mark up"));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(callsTo(fetch, UP)).toHaveLength(1);

    await saving.release(answer(openai()));
    await pass();

    expect(popUps()).toHaveTextContent("OpenAI marked up");
    expect(screen.queryByRole("button", { name: "Mark up" })).not.toBeInTheDocument();
  });

  it("can have both real providers down at once", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [providers(true, true)] });

    await open("/providers");

    expect(screen.getAllByRole("button", { name: "Mark up" })).toHaveLength(2);
  });

  it("saves the picked fake mode, and Save is off until another mode is picked", async () => {
    const saving = held();
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [LIST]: [providers(), providers(false, false, "never_starts")],
      [MODE]: [saving.reply],
    });
    await open("/providers");
    expect(button("Save")).toBeDisabled();

    await choose("Never starts");
    await press("Save");
    fireEvent.click(button("Save"));
    await saving.release(answer({ mode: "never_starts" }));
    await pass();

    expect(callsTo(fetch, MODE)).toHaveLength(1);
    expect(callsTo(fetch, MODE)[0][1]).toMatchObject({ method: "PUT", body: '{"mode":"never_starts"}' });
    expect(popUps()).toHaveTextContent("Mode saved · logged in the audit");
    expect(pick()).toHaveTextContent("Never starts");
    expect(button("Save")).toBeDisabled();
  });

  it("keeps the pick and the page when a save fails", async () => {
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [LIST]: [providers()], [MODE]: [unreachable] });
    await open("/providers");

    await choose("Slow");
    await press("Save");

    expect(popUps()).toHaveTextContent("Can't reach the gateway");
    expect(pick()).toHaveTextContent("Slow");
    expect(button("Save")).toBeEnabled();
    expect(callsTo(fetch, LIST)).toHaveLength(1);
  });

  it("keeps a mode picked while another is being saved", async () => {
    const saving = held();
    gateway({
      "/api/me": [answer(ADMIN)],
      [LIST]: [providers(), providers(false, false, "slow")],
      [MODE]: [saving.reply],
    });
    await open("/providers");

    await choose("Slow");
    await press("Save");
    await choose("Error");
    await saving.release(answer({ mode: "slow" }));
    await pass();

    expect(pick()).toHaveTextContent("Error");
    expect(button("Save")).toBeEnabled();
  });

  it("warns that both will be refused when the other provider is already down", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [providers(false, true)] });
    await open("/providers");

    await press("Mark down");

    expect(screen.getByRole("alertdialog", { name: "Mark OpenAI down?" })).toHaveAccessibleDescription(
      "Anthropic is down too, so requests to both will be refused until you mark one up."
    );
    await confirmWith("Cancel");
  });

  it.each([
    ["an admin", ADMIN, "Mark a provider down to send every request to the backup. Changes go in the audit."],
    ["a viewer", VIEWER, "Which providers are up or down, and the fake provider's mode."],
  ])("describes itself to %s", async (_, me, description) => {
    gateway({ "/api/me": [answer(me)], [LIST]: [providers()] });

    await open("/providers");

    expect(screen.getByText(description)).toBeInTheDocument();
  });

  it("shows the real providers when the fake provider isn't listed", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [answer({ providers: [openai(), anthropic()] })] });

    await open("/providers");

    expect(states()).toHaveLength(2);
    expect(screen.queryByRole("heading", { name: "Fake provider" })).not.toBeInTheDocument();
  });

  it("offers to try again when no provider is listed", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [answer({ providers: [] }), providers()] });
    await open("/providers");

    await press("Try again");

    expect(states()).toHaveLength(2);
  });

  it("says so when trying again for that fails", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [answer({ providers: [] }), unreachable] });
    await open("/providers");

    await press("Try again");

    expect(popUps()).toHaveTextContent("Couldn't load the page again. What you see may be out of date.");
  });

  it("offers the eight modes", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [providers()] });
    await open("/providers");

    fireEvent.click(pick());
    await pass();

    expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual([
      "Normal",
      "Slow",
      "Never starts",
      "Stops halfway",
      "Error",
      "Too many requests",
      "Out of money",
      "Written wrong",
    ]);
  });

  it("gives a viewer the states and the mode in words, with no buttons and no pick", async () => {
    gateway({ "/api/me": [answer(VIEWER)], [LIST]: [providers(true, false, "out_of_money")] });

    await open("/providers");

    expect(states()).toEqual(["OOpenAI Downgpt-6-luna", "AAnthropic Upclaude-haiku-5-5"]);
    expect(screen.getByText("Out of money")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Mark|Save/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("says a refusal and loads the current state", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [LIST]: [providers(true), providers()],
      [UP]: [refused(409, "out_of_date", "OpenAI is already up")],
    });
    await open("/providers");

    await press("Mark up");

    expect(popUps()).toHaveTextContent("OpenAI is already up");
    expect(states()[0]).toContain("Up");
    expect(screen.queryByRole("button", { name: "Mark up" })).not.toBeInTheDocument();
  });

  it("says it can't reach the gateway, and Try again loads the page", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [unreachable, providers()] });
    await open("/providers");
    expect(screen.getByRole("heading", { name: "Can't reach the gateway" })).toBeInTheDocument();

    await press("Try again");

    expect(states()).toHaveLength(2);
  });
});
