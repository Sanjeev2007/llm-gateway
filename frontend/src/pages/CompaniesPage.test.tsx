import { toast } from "@ui-sdk/react/toast";
import { act, fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ADMIN,
  VIEWER,
  answer,
  callsTo,
  confirmWith,
  gateway,
  held,
  open,
  pass,
  popUps,
  press,
  refused,
  unreachable,
} from "../test-gateway";

const LIST = "/api/companies";
const DOWN = "/api/companies/openai/down";
const UP = "/api/companies/openai/up";
const MODE = "/api/companies/northwind/mode";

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
const companies = (openaiDown = false, anthropicDown = false, mode = "normal") =>
  answer({ companies: [openai(openaiDown), anthropic(anthropicDown), northwind(mode)] });

const states = () => [...document.querySelectorAll(".companies li")].map((row) => row.textContent);
const button = (name: string) => screen.getByRole("button", { name });
const pick = () => screen.getByRole("combobox", { name: "Northwind AI mode" });

async function choose(mode: string) {
  fireEvent.click(pick());
  await pass();
  fireEvent.click(screen.getByRole("option", { name: mode }));
  await pass();
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  act(() => toast.dismiss());
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("the Companies page", () => {
  it("shows each real company up or down with its models, and the fake provider", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [companies(false, true, "slow")] });

    await open("/companies");

    expect(states()).toEqual(["OOpenAI Upgpt-6-lunaMark down", "AAnthropic Downclaude-haiku-5-5Mark up"]);
    expect(pick()).toHaveTextContent("Slow");
    expect(screen.getByText(/For testing/)).toHaveTextContent(
      "Model northwind-1. For testing. Goes back to normal after a restart."
    );
  });

  it("asks before marking a company down, and only Confirm does it", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [LIST]: [companies(), companies(true)],
      [DOWN]: [answer(openai(true))],
    });
    await open("/companies");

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

  it("marks a company up straight away, once however often it's pressed", async () => {
    const saving = held();
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [LIST]: [companies(true), companies()],
      [UP]: [saving.reply],
    });
    await open("/companies");

    await press("Mark up");
    fireEvent.click(button("Mark up"));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(callsTo(fetch, UP)).toHaveLength(1);

    await saving.release(answer(openai()));
    await pass();

    expect(popUps()).toHaveTextContent("OpenAI marked up");
    expect(screen.queryByRole("button", { name: "Mark up" })).not.toBeInTheDocument();
  });

  it("can have both real companies down at once", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [companies(true, true)] });

    await open("/companies");

    expect(screen.getAllByRole("button", { name: "Mark up" })).toHaveLength(2);
  });

  it("saves the picked fake mode, and Save is off until another mode is picked", async () => {
    const saving = held();
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      [LIST]: [companies(), companies(false, false, "never_starts")],
      [MODE]: [saving.reply],
    });
    await open("/companies");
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
    const fetch = gateway({ "/api/me": [answer(ADMIN)], [LIST]: [companies()], [MODE]: [unreachable] });
    await open("/companies");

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
      [LIST]: [companies(), companies(false, false, "slow")],
      [MODE]: [saving.reply],
    });
    await open("/companies");

    await choose("Slow");
    await press("Save");
    await choose("Error");
    await saving.release(answer({ mode: "slow" }));
    await pass();

    expect(pick()).toHaveTextContent("Error");
    expect(button("Save")).toBeEnabled();
  });

  it("warns that both will be refused when the other company is already down", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [companies(false, true)] });
    await open("/companies");

    await press("Mark down");

    expect(screen.getByRole("alertdialog", { name: "Mark OpenAI down?" })).toHaveAccessibleDescription(
      "Anthropic is down too, so requests to both will be refused until you mark one up."
    );
    await confirmWith("Cancel");
  });

  it.each([
    ["an admin", ADMIN, "Mark a company down to send every request to the backup. Changes go in the audit."],
    ["a viewer", VIEWER, "Which AI companies are up or down, and the fake provider's mode."],
  ])("describes itself to %s", async (_, me, description) => {
    gateway({ "/api/me": [answer(me)], [LIST]: [companies()] });

    await open("/companies");

    expect(screen.getByText(description)).toBeInTheDocument();
  });

  it("shows the real companies when the fake provider isn't listed", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [answer({ companies: [openai(), anthropic()] })] });

    await open("/companies");

    expect(states()).toHaveLength(2);
    expect(screen.queryByRole("heading", { name: "Fake provider" })).not.toBeInTheDocument();
  });

  it("offers to try again when no company is listed", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [answer({ companies: [] }), companies()] });
    await open("/companies");

    await press("Try again");

    expect(states()).toHaveLength(2);
  });

  it("says so when trying again for that fails", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [answer({ companies: [] }), unreachable] });
    await open("/companies");

    await press("Try again");

    expect(popUps()).toHaveTextContent("Couldn't load the page again. What you see may be out of date.");
  });

  it("offers the eight modes", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [companies()] });
    await open("/companies");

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
    gateway({ "/api/me": [answer(VIEWER)], [LIST]: [companies(true, false, "out_of_money")] });

    await open("/companies");

    expect(states()).toEqual(["OOpenAI Downgpt-6-luna", "AAnthropic Upclaude-haiku-5-5"]);
    expect(screen.getByText("Out of money")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Mark|Save/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("says a refusal and loads the current state", async () => {
    gateway({
      "/api/me": [answer(ADMIN)],
      [LIST]: [companies(true), companies()],
      [UP]: [refused(409, "out_of_date", "OpenAI is already up")],
    });
    await open("/companies");

    await press("Mark up");

    expect(popUps()).toHaveTextContent("OpenAI is already up");
    expect(states()[0]).toContain("Up");
    expect(screen.queryByRole("button", { name: "Mark up" })).not.toBeInTheDocument();
  });

  it("says it can't reach the gateway, and Try again loads the page", async () => {
    gateway({ "/api/me": [answer(ADMIN)], [LIST]: [unreachable, companies()] });
    await open("/companies");
    expect(screen.getByRole("heading", { name: "Can't reach the gateway" })).toBeInTheDocument();

    await press("Try again");

    expect(states()).toHaveLength(2);
  });
});
