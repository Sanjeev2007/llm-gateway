// Task 132: the timeframe list, its two date boxes, and the choice kept in the page's address.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { BrowserRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { pass } from "../test-gateway";
import { TimeframePicker, useTimeframe, type Timeframe } from "./TimeframePicker";

/** What the page would send now. */
let sent: Timeframe;

function Page() {
  const [timeframe, setTimeframe] = useTimeframe("week");
  sent = timeframe;
  return (
    <>
      <TimeframePicker value={timeframe} onPick={setTimeframe} />
      <output>{useLocation().search}</output>
    </>
  );
}

function open(search = "") {
  window.history.pushState({}, "", `/audit${search}`);
  return render(
    <BrowserRouter>
      <Page />
    </BrowserRouter>,
  );
}

const list = () => screen.getByRole("combobox", { name: "Timeframe" });
const box = (label: string) => screen.getByRole<HTMLInputElement>("textbox", { name: label });
const address = () => window.location.search;

async function choose(name: string) {
  fireEvent.click(list());
  await pass(50);
  fireEvent.click(screen.getByRole("option", { name }));
  await pass(500);
}

async function typeDate(label: string, value: string) {
  act(() => box(label).focus());
  fireEvent.change(box(label), { target: { value } });
  fireEvent.keyDown(box(label), { key: "Enter" });
  await pass();
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date(2026, 11, 24, 15, 30));
});

afterEach(() => {
  vi.useRealTimers();
});

describe("Timeframe picker", () => {
  it("starts on the page's default, without date boxes", () => {
    open();
    expect(sent).toEqual({ timeframe: "week" });
    expect(list()).toHaveTextContent("1 week");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("offers the six choices", async () => {
    open();
    fireEvent.click(list());
    await pass(50);
    expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual([
      "Last hour", "1 day", "3 days", "1 week", "1 month", "Custom",
    ]);
  });

  it.each([
    ["Last hour", "hour"],
    ["1 day", "day"],
    ["3 days", "3-days"],
    ["1 month", "month"],
  ])("sends %s and keeps it over a reload", async (name, value) => {
    const page = open();
    await choose(name);
    expect(sent).toEqual({ timeframe: value });
    expect(address()).toBe(`?timeframe=${value}`);
    page.unmount();
    open(address());
    expect(list()).toHaveTextContent(name);
    expect(sent).toEqual({ timeframe: value });
  });

  it("keeps the last timeframe until both custom dates are there, and keeps them over a reload", async () => {
    const page = open("?timeframe=day");
    await choose("Custom");
    await typeDate("From date", "14/12/2026");
    expect(sent).toEqual({ timeframe: "day" });
    expect(address()).toBe("?timeframe=day");
    expect(box("From date").value).toBe("14/12/2026");
    await typeDate("To date", "20/12/2026");
    const custom = { timeframe: "custom", from: "2026-12-14", to: "2026-12-20" };
    expect(sent).toEqual(custom);
    expect(address()).toBe("?timeframe=custom&from=2026-12-14&to=2026-12-20");
    page.unmount();
    open(address());
    expect(sent).toEqual(custom);
    expect(box("From date").value).toBe("14/12/2026");
    expect(box("To date").value).toBe("20/12/2026");
  });

  it("says when To is before From, and keeps the last timeframe", async () => {
    open("?timeframe=custom&from=2026-12-14&to=2026-12-20");
    await typeDate("To date", "13/12/2026");
    expect(screen.getByRole("alert")).toHaveTextContent("To can't be before From");
    expect(sent).toEqual({ timeframe: "custom", from: "2026-12-14", to: "2026-12-20" });
    await typeDate("To date", "14/12/2026");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(sent).toEqual({ timeframe: "custom", from: "2026-12-14", to: "2026-12-14" });
  });

  it.each(["31/02/2026", "abc"])("says at its box that %s is no date, and keeps the last timeframe", async (text) => {
    open("?timeframe=custom&from=2026-12-14&to=2026-12-20");
    await typeDate("To date", text);
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a date as dd/mm/yyyy");
    expect(box("To date")).toHaveAccessibleDescription("Enter a date as dd/mm/yyyy");
    expect(box("From date")).not.toHaveAccessibleDescription();
    expect(box("To date").value).toBe(text);
    expect(sent).toEqual({ timeframe: "custom", from: "2026-12-14", to: "2026-12-20" });
    await typeDate("To date", "21/12/2026");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(sent).toEqual({ timeframe: "custom", from: "2026-12-14", to: "2026-12-21" });
  });

  it("applies nothing while To is no date, though it was refused before", async () => {
    open("?timeframe=day");
    await choose("Custom");
    await typeDate("From date", "22/12/2026");
    await typeDate("To date", "20/12/2026");
    await typeDate("To date", "abc");
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a date as dd/mm/yyyy"); // and no older message
    await typeDate("From date", "19/12/2026");
    expect(sent).toEqual({ timeframe: "day" });
    expect(address()).toBe("?timeframe=day");
    await typeDate("To date", "21/12/2026");
    expect(sent).toEqual({ timeframe: "custom", from: "2026-12-19", to: "2026-12-21" });
  });

  it.each([
    ["From date", "To date", "13/12/2026", "20/12/2026", { from: "2026-12-13", to: "2026-12-20" }],
    ["To date", "From date", "21/12/2026", "14/12/2026", { from: "2026-12-14", to: "2026-12-21" }],
  ])("applies a new %s only once the other box, emptied of nonsense, shows its date again", async (...row) => {
    const [changed, broken, date, again, days] = row;
    open("?timeframe=custom&from=2026-12-14&to=2026-12-20");
    await typeDate(broken, "abc");
    await typeDate(changed, date);
    expect(sent).toEqual({ timeframe: "custom", from: "2026-12-14", to: "2026-12-20" });
    await typeDate(broken, again); // the date the box held before
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(sent).toEqual({ timeframe: "custom", ...days });
  });

  it("keeps the last timeframe when a date is cleared", async () => {
    open("?timeframe=custom&from=2026-12-14&to=2026-12-20");
    await typeDate("From date", "");
    expect(box("From date").value).toBe("");
    expect(sent).toEqual({ timeframe: "custom", from: "2026-12-14", to: "2026-12-20" });
  });

  it("drops the dates and any half-typed custom for another choice", async () => {
    open("?timeframe=custom&from=2026-12-14&to=2026-12-20");
    await choose("1 day");
    expect(address()).toBe("?timeframe=day");
    await choose("Custom");
    await choose("1 day");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(sent).toEqual({ timeframe: "day" });
  });

  it("says when From is after today, and keeps the last timeframe", async () => {
    open("?timeframe=day");
    await choose("Custom");
    await typeDate("From date", "25/12/2026");
    await typeDate("To date", "26/12/2026");
    expect(screen.getByRole("alert")).toHaveTextContent("From can't be after today");
    expect(address()).toBe("?timeframe=day");
    await typeDate("From date", "24/12/2026");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(sent).toEqual({ timeframe: "custom", from: "2026-12-24", to: "2026-12-26" });
  });

  it("forgets a half-typed custom when the address changes", async () => {
    open("?timeframe=day");
    await choose("Custom");
    await typeDate("From date", "14/12/2026");
    // As Back or Forward does it.
    window.history.pushState({}, "", "/audit?timeframe=hour");
    await act(async () => void window.dispatchEvent(new PopStateEvent("popstate")));
    expect(list()).toHaveTextContent("Last hour");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("replaces the history entry, so Back leaves the page", async () => {
    open();
    const entries = window.history.length;
    await choose("1 day");
    expect(address()).toBe("?timeframe=day");
    expect(window.history.length).toBe(entries);
  });

  it("takes the earliest day, 1 Jan 2000", () => {
    open("?timeframe=custom&from=2000-01-01&to=2026-12-14");
    expect(sent).toEqual({ timeframe: "custom", from: "2000-01-01", to: "2026-12-14" });
  });

  it("keeps the address's other parameters", async () => {
    open("?also=7&search=a+b");
    await choose("Custom");
    await typeDate("From date", "14/12/2026");
    await typeDate("To date", "20/12/2026");
    expect(address()).toBe("?also=7&search=a+b&timeframe=custom&from=2026-12-14&to=2026-12-20");
    await choose("Last hour");
    expect(address()).toBe("?also=7&search=a+b&timeframe=hour");
  });

  it.each([
    "?timeframe=year",
    "?timeframe=custom",
    "?timeframe=custom&from=2026-12-14",
    "?timeframe=custom&from=2026-12-20&to=2026-12-14",
    "?timeframe=custom&from=2026-02-30&to=2026-12-14",
    "?timeframe=custom&from=yesterday&to=2026-12-14",
    "?timeframe=custom&from=1999-12-31&to=2026-12-14",
    "?timeframe=custom&from=0202-12-14&to=2026-12-14",
    "?timeframe=custom&from=2026-12-25&to=2026-12-26",
    "?timeframe=custom&from=2026-12-14&to=9999-12-31",
  ])("falls back to the page's default for %s", (search) => {
    open(search);
    expect(sent).toEqual({ timeframe: "week" });
    expect(list()).toHaveTextContent("1 week");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("sends no dates that came with another choice", () => {
    open("?timeframe=day&from=2026-12-14&to=2026-12-20");
    expect(sent).toEqual({ timeframe: "day" });
  });
});
