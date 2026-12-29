// Task 169: by model. The provider pick of the Live map and Usage lists each provider's models under it, and the
// Requests page groups by model.
import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  ADMIN,
  USAGE_TOTAL,
  answer,
  callsTo,
  fakeTimersForEachTest,
  gateway,
  open,
  pass,
  pickFrom,
  press,
} from "../test-gateway";

fakeTimersForEachTest();

const PROVIDERS = answer({
  providers: [
    { name: "openai", models: ["gpt-6-luna"] },
    { name: "anthropic", models: ["claude-haiku-5-5"] },
    { name: "northwind", models: ["northwind-1", "northwind-2"] },
  ],
});

const report = answer({
  price_list: "real",
  step: "day",
  total: USAGE_TOTAL,
  before: null,
  series: [{ starts_at: "2026-12-23T00:00:00+05:30", ...USAGE_TOTAL }],
  models: [],
  reasons: [],
  apps: [{ app: { id: 7, name: "Pilot", deleted: false }, ...USAGE_TOTAL, last_request: "2026-12-23T10:00:00+05:30" }],
});

const MONTH = "/api/usage?timeframe=month";
const TWO = `${MONTH}&provider=northwind&model=northwind-2`;
const list = () => screen.getByRole("combobox", { name: "Provider" });

async function options() {
  list().click();
  await pass(50);
  return screen.getAllByRole("option").map((option) => [option.textContent, option.classList.contains("inner")]);
}

async function openUsage(path = "/usage", replies = {}) {
  const fetch = gateway({
    "/api/me": [answer(ADMIN)],
    "/api/providers": [PROVIDERS],
    [MONTH]: [report],
    [TWO]: [report],
    ...replies,
  });
  await open(path);
  return fetch;
}

describe("the pick of a model", () => {
  it("lists each provider's models under it", async () => {
    await openUsage();
    expect(await options()).toEqual([
      ["All providers", false],
      ["OpenAI", false],
      ["gpt-6-luna", true],
      ["Anthropic", false],
      ["claude-haiku-5-5", true],
      ["Northwind AI", false],
      ["northwind-1", true],
      ["northwind-2", true],
    ]);
  });

  it("asks for the model, keeps it in the address, and hands it to an app's page", async () => {
    const fetch = await openUsage();
    await pickFrom("Provider", "northwind-2");

    expect(callsTo(fetch, TWO)).toHaveLength(1);
    expect(window.location.search).toBe("?provider=northwind&model=northwind-2");
    expect(list()).toHaveTextContent("northwind-2");
    expect(screen.getByRole("link", { name: "Pilot" })).toHaveAttribute(
      "href",
      "/apps/7?timeframe=month&provider=northwind&model=northwind-2"
    );
  });

  it("drops the model when a provider is picked again", async () => {
    await openUsage("/usage?provider=northwind&model=northwind-2", {
      [`${MONTH}&provider=northwind`]: [report],
    });
    await pickFrom("Provider", "Northwind AI");
    expect(window.location.search).toBe("?provider=northwind");
  });

  it("lists a picked model that's gone from the settings file", async () => {
    await openUsage("/usage?provider=openai&model=gpt-5", { [`${MONTH}&provider=openai&model=gpt-5`]: [report] });
    expect(list()).toHaveTextContent("gpt-5");
    expect((await options()).slice(1, 4)).toEqual([
      ["OpenAI", false],
      ["gpt-6-luna", true],
      ["gpt-5", true],
    ]);
  });

  it("takes a model without a provider as none", async () => {
    await openUsage("/usage?model=northwind-2");
    expect(list()).toHaveTextContent("All providers");
  });

  it("is what Download CSV saves", async () => {
    const csv = "/api/usage.csv?timeframe=month&provider=northwind&model=northwind-2";
    const fetch = await openUsage("/usage?provider=northwind&model=northwind-2", {
      [csv]: [answer({ error: { type: "bad_request", message: "no" } })],
    });
    await press("Download CSV");
    expect(callsTo(fetch, csv)).toHaveLength(1);
  });

  const map = (measure: string) =>
    answer({
      price_list: "real",
      tiles: { requests_per_minute: null, answered: null, reply_time: null, spent: { amount: "1.00", budget: "9.00" } },
      apps: [{ id: 7, name: "Pilot", requests: 3, refused: 0, failed: 0, blocked: null }],
      more_blocked: 0,
      other_apps: [],
      gateway: { running: 0, requests: measure === "requests" ? 3 : 0, refused: 0, unknown_key: 0, amount: "0.00" },
      providers: [],
    });

  async function openMap(measure: string, news: object[] = []) {
    const view = `measure=${measure}&timeframe=day&provider=northwind&model=northwind-2`;
    const asked = "/api/live-map/news?provider=northwind&model=northwind-2";
    const answered = { last: 1, awaited: [], blocked: [], providers: {} };
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/providers": [PROVIDERS],
      [`/api/live-map?${view}`]: [map(measure)],
      [asked]: [answer({ ...answered, requests: news })],
      "/api/live-map/news?after=1&provider=northwind&model=northwind-2": [answer({ ...answered, requests: [] })],
    });
    await open(`/?bands=${measure}&timeframe=day&provider=northwind&model=northwind-2`);
    return { fetch, asked, view };
  }

  it("is what the Live map and its news are asked for", async () => {
    const { fetch, asked } = await openMap("requests");

    expect(callsTo(fetch, asked)).toHaveLength(1);
    expect(screen.getByRole("link", { name: /Pilot/ })).toHaveAttribute(
      "href",
      "/apps/7?timeframe=day&provider=northwind&model=northwind-2"
    );
    expect(screen.getByRole("link", { name: /^Gateway:/ })).toHaveAttribute(
      "href",
      "/usage?timeframe=day&provider=northwind&model=northwind-2"
    );
    expect(screen.getByText(/count only for the provider, not for a model/)).toBeInTheDocument();
  });

  it("says that the map's money of this month is the whole provider's", async () => {
    await openMap("budget");
    expect(screen.getByText("Spent this month, all of Northwind AI")).toBeInTheDocument();
    expect(screen.getByText("No budgets for Northwind AI yet.")).toBeInTheDocument();
  });

  it("draws no dot for another model's request, and reads the numbers again", async () => {
    const other = { code: "a1", app_id: 7, providers: ["northwind"], status: "failed", no_dot: true };
    const { fetch, view } = await openMap("requests", [other]);
    expect(document.querySelectorAll(".dot")).toHaveLength(0);
    await pass(20_000);
    expect(callsTo(fetch, `/api/live-map?${view}`).length).toBeGreaterThan(1);
  });
});

describe("requests grouped by model", () => {
  const groups = answer({
    price_list: "real",
    more: false,
    count: 7,
    count_is_more: false,
    groups: [
      { provider: "northwind", model: "northwind-2", requests: 3 },
      { provider: "northwind", model: "northwind-1", requests: 2 },
      { provider: "northwind", model: null, requests: 1 },
      { provider: null, model: null, requests: 1 },
    ],
  });
  const nothing = answer({ price_list: "real", more: false, requests: [] });

  it("names each group by its model and provider, and opens to exactly its requests", async () => {
    const fetch = gateway({
      "/api/me": [answer(ADMIN)],
      "/api/requests": [nothing],
      "/api/requests/groups?by=model": [groups],
      "/api/requests?provider=northwind&model=northwind-2": [nothing],
      "/api/requests?provider=northwind&model=": [nothing],
      "/api/requests?provider=none": [nothing],
    });
    await open("/requests");
    await pickFrom("Grouping", "By model");

    const headers = screen.getAllByRole("heading", { level: 2 }).map((heading) => within(heading).getByRole("button"));
    expect(headers.map((button) => button.textContent)).toEqual([
      "northwind-2Northwind AI3",
      "northwind-1Northwind AI2",
      "Northwind AIno model1",
      "No provider1",
    ]);
    for (const button of [headers[0], headers[2], headers[3]]) {
      button.click();
      await pass();
    }
    expect(callsTo(fetch, "/api/requests?provider=northwind&model=northwind-2")).toHaveLength(1);
    expect(callsTo(fetch, "/api/requests?provider=northwind&model=")).toHaveLength(1);
    expect(callsTo(fetch, "/api/requests?provider=none")).toHaveLength(1);
    expect(screen.getAllByRole("cell", { name: "No requests match" })).toHaveLength(3);
  });
});
