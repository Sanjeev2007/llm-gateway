// The Usage page (a small part of tasks 83 and 85), inside the whole app with a stand-in gateway.
import { act, screen, within } from "@testing-library/react";
import { toast } from "@ui-sdk/react/toast";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AppUsage, PriceList, UsageTotals } from "../api";
import { ADMIN, VIEWER, answer, follow, gateway, heading, held, open, press, unreachable, type Reply } from "../test-gateway";

const NOW = new Date(2026, 11, 23, 15, 0, 0);

const TOTAL: UsageTotals = {
  requests: 1204,
  done: 6,
  refused: 2,
  failed: 1,
  tokens_in: 1240,
  tokens_out: 310,
  real_cost: "0.00002",
  demo_cost: "0.1562",
};

function row(app: AppUsage["app"], more: Partial<AppUsage> = {}): AppUsage {
  return { app, ...TOTAL, last_request: new Date(NOW.getTime() - 120_000).toISOString(), ...more };
}
const PILOT = row({ id: 7, name: "Pilot", deleted: false });

const usage = (apps: AppUsage[], total: Partial<UsageTotals> = {}, price_list: PriceList = "real") =>
  answer({ price_list, total: { ...TOTAL, ...total }, apps });

async function openUsage(reply: Reply, me: object = ADMIN) {
  gateway({ "/api/me": [answer(me)], "/api/usage": [reply] });
  await open("/usage");
}

/** The tile with this label: its number and the line under it. */
function tile(label: string) {
  const [box] = screen.getAllByText(label).flatMap((text) => text.closest<HTMLElement>(".tile") ?? []);
  return [...box.children].slice(1).map((line) => line.textContent);
}

/** Each row's cells but the arrow, top to bottom. */
const rows = () =>
  screen
    .getAllByRole("row")
    .slice(1)
    .map((line) => [...line.querySelectorAll("td")].slice(0, -1).map((cell) => cell.textContent));

const columns = () => screen.getAllByRole("columnheader").map((cell) => cell.textContent);

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
});

afterEach(() => {
  act(() => toast.dismiss());
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("Usage page", () => {
  it("shows the four totals and a row per app", async () => {
    await openUsage(usage([PILOT]));

    expect(screen.getByText("The last 7 days, added up from the request log.")).toBeInTheDocument();
    expect(tile("Cost")).toEqual(["<$0.0001"]);
    expect(tile("Tokens")).toEqual(["1,550", "1,240 in · 310 out"]);
    expect(tile("Requests")).toEqual(["1,204", "2 refused · 1 failed"]);
    expect(tile("Answered")).toEqual(["66.7%", "6 of 9 finished"]);
    expect(columns()).toEqual(["App", "Requests", "Tokens", "Cost", "Answered", "Last request", ""]);
    expect(rows()).toEqual([["PPilot", "1,204", "1,550", "<$0.0001", "66.7%", "2 min ago"]]);
    expect(screen.queryByText("Demo prices")).not.toBeInTheDocument();
  });

  it("shows demo costs, with the real one under the total, when the demo list is in use", async () => {
    await openUsage(usage([PILOT], {}, "demo"));

    expect(screen.getByText("Demo prices")).toBeInTheDocument();
    expect(tile("Cost (demo)")).toEqual(["$0.1562", "real <$0.0001"]);
    expect(columns()[3]).toBe("Cost (demo)");
    expect(rows()[0][3]).toBe("$0.1562");
  });

  it("shows a dash for Answered while nothing has finished", async () => {
    const running = { requests: 1, done: 0, refused: 0, failed: 0 };
    await openUsage(usage([{ ...PILOT, ...running }], running));

    expect(tile("Answered")[0]).toBe("–");
    expect(rows()[0][4]).toBe("–");
  });

  it("marks a deleted app, keeps the gateway's order, and has no link for made-up keys", async () => {
    const nothing = { requests: 3, done: 0, refused: 3, failed: 0, tokens_in: 0, tokens_out: 0, real_cost: "0.00" };
    await openUsage(usage([row({ id: 3, name: "Old pilot", deleted: true }), PILOT, row(null, nothing)]));

    expect(rows().map(([app]) => app)).toEqual(["OOld pilot (deleted)", "PPilot", "?No appunknown key"]);
    expect(rows()[2].slice(1, 5)).toEqual(["3", "0", "$0.0000", "0.0%"]);
    const links = within(screen.getByRole("table")).getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/apps/3", "/apps/7"]);
  });

  it("opens an app's page from its row", async () => {
    await openUsage(usage([PILOT]));

    await follow("Pilot");

    expect(window.location.pathname).toBe("/apps/7");
  });

  it("says so when there were no requests in 7 days", async () => {
    await openUsage(usage([]));

    expect(heading("No usage yet")).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 }).map((title) => title.textContent)).toEqual(["Usage"]);
    expect(screen.getByText("No app has sent a request in the last 7 days.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByText("Tokens")).not.toBeInTheDocument();
  });

  it("shows a viewer the same", async () => {
    await openUsage(usage([PILOT]), VIEWER);

    expect(rows()).toHaveLength(1);
  });

  it("shows it's loading, then that the gateway can't be reached, and tries again", async () => {
    const first = held();
    gateway({ "/api/me": [answer(ADMIN)], "/api/usage": [first.reply, unreachable, usage([PILOT])] });
    await open("/usage");
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();

    await first.release(() => new Response("", { status: 502 }));
    expect(heading("Can't reach the gateway")).toBeInTheDocument();
    await press("Try again");
    expect(heading("Can't reach the gateway")).toBeInTheDocument();

    await press("Try again");
    expect(rows()).toHaveLength(1);
  });
});
