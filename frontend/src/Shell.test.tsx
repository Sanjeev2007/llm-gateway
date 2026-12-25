import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Me } from "./api";
import Shell from "./Shell";
import { ADMIN, answer, follow, gateway, held, open as openApp, refused, unreachable, whereAmI } from "./test-gateway";

const admin: Me = {
  username: "raj",
  role: "admin",
  status: "approved",
  company_name: "Veridian Insights",
};
const viewer: Me = { ...admin, username: "maria", role: "viewer" };

const ALL_PAGES = ["Live map", "Usage", "Requests", "Apps", "Providers", "People", "Audit"];

function open(me: Me, address = "/", onLogOut = () => {}) {
  render(
    <MemoryRouter initialEntries={[address]}>
      <Shell me={me} onLogOut={onLogOut} />
    </MemoryRouter>
  );
}

function menu() {
  return within(screen.getByRole("navigation", { name: "Pages" }));
}

function title() {
  return screen.getByRole("heading", { level: 1 });
}

describe("Dashboard frame", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.add("dark");
    // The pages stay loading: only the frame around them is tested here.
    vi.spyOn(globalThis, "fetch").mockReturnValue(new Promise(() => {}));
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("lets an admin click through all 7 pages, in the menu's order", () => {
    open(admin);

    expect(menu().getAllByRole("link").map((link) => link.textContent)).toEqual(ALL_PAGES);
    for (const name of ALL_PAGES) {
      fireEvent.click(menu().getByRole("link", { name }));

      expect(title()).toHaveTextContent(name);
      expect(whereAmI()).toHaveTextContent(name);
      expect(menu().getByRole("link", { current: "page" })).toHaveTextContent(name);
    }
  });

  it.each([
    ["/apps/3", "Apps", "App"],
    ["/requests/survey-chat_20261223_101500_8f3k", "Requests", "Request"],
  ])("keeps the menu lit on the inner page %s", (address, section, heading) => {
    open(admin, address);

    expect(title()).toHaveTextContent(heading);
    expect(whereAmI()).toHaveTextContent(section);
    expect(menu().getByRole("link", { current: "page" })).toHaveTextContent(section);
  });

  it("has one title on each list page: loading, loaded and after moving on", async () => {
    vi.useFakeTimers();
    const app = { id: 1, name: "Survey chat", developers: 1 };
    // Every number the gateway sends: a graph can't be drawn from a missing one.
    const total = {
      requests: 1,
      done: 1,
      refused: 0,
      failed: 0,
      tokens_in: 1,
      tokens_out: 1,
      real_cost: "0.01",
      demo_cost: "0.00",
      median_ms: 900,
      p95_ms: 900,
    };
    const openai = { name: "openai", label: "OpenAI", is_down: false, models: ["gpt-6-luna"], mode: null };
    const person = { username: "maria", email: "maria@example.com", role: "viewer", status: "approved" };
    const loaded: [name: string, address: string, data: object][] = [
      ["Live map", "/api/live-map?measure=budget&timeframe=3-days", {
        tiles: { requests_per_minute: null, answered: null, reply_time: null, spent: { amount: "1.00", budget: "5.00" } },
        apps: [{ ...app, requests: 1, refused: 0, failed: 0 }],
        other_apps: [],
        gateway: { running: 0, requests: 1, refused: 0, unknown_key: 0 },
        providers: [{ ...openai, answered: 1, failed: 0 }],
      }],
      ["Usage", "/api/usage?timeframe=month", {
        price_list: "real",
        step: "day",
        total,
        series: [{ ...total, starts_at: "2026-12-20T00:00:00Z" }],
        models: [],
        reasons: [],
        apps: [{ ...total, app, last_request: "2026-12-20T09:10:00Z" }],
      }],
      ["Requests", "/api/requests", {
        price_list: "real",
        more: false,
        requests: [{ request_id: "a", app: null, status: "done", reason: null, backup: false, sent_at: "2026-12-20T09:10:00Z" }],
      }],
      ["Apps", "/api/apps", { price_list: "real", apps: [{ ...app, status: "active", key_state: "none", found_by_developers: [], requests_7d: 0, spent: "0", last_used: null }] }],
      ["Providers", "/api/providers", { providers: [openai] }],
      ["People", "/api/people", {
        waiting: { people: [], total: 0, more: false },
        people: { people: [person, { ...person, username: "raj" }], total: 2, more: false },
        everyone: { waiting: 0, people: 2, blocked: 0 },
        blocked: { people: [], total: 0, more: false },
      }],
      ["Audit", "/api/audit?timeframe=week", { total: 1, records: [{ id: 1, when: "2026-12-20T09:10:00Z", who: "raj", kind: "App", what: "Added Survey chat", from: null, to: null }] }],
    ];
    const waiting = loaded.map(() => held());
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/audit/filters": [answer({ who: [], kinds: [], gateway: false })],
      ...Object.fromEntries(loaded.map(([, address], page) => [address, [waiting[page].reply]])),
    });
    const titles = () => screen.getAllByRole("heading", { level: 1 }).map((heading) => heading.textContent!.trim());
    await openApp("/");

    for (const [page, [name, , data]] of loaded.entries()) {
      await follow(name);
      expect(titles()).toEqual([name]);

      await waiting[page].release(answer(data));
      expect(screen.queryByRole("status", { name: "Loading" })).not.toBeInTheDocument();
      expect(titles()).toEqual([name === "Audit" ? "Audit 1 entry" : name]);
      expect(whereAmI()).toHaveTextContent(name);
    }
    vi.useRealTimers();
  });

  it.each([
    ["can't be loaded", () => unreachable],
    ["is empty", (data: object) => answer(data)],
  ])("has one title on each page when what's asked for %s", async (how, reply) => {
    vi.useFakeTimers();
    const nothing = { price_list: "real", total: 0, more: false };
    const pages: [name: string, address: string, data: object, box: string][] = [
      ["Live map", "/api/live-map?measure=budget&timeframe=3-days", { apps: [], gateway: {}, providers: [] }, "No apps yet"],
      ["Usage", "/api/usage?timeframe=month", { ...nothing, total: { requests: 0 }, apps: [] }, "No usage in this timeframe"],
      ["Requests", "/api/requests", { ...nothing, requests: [] }, "No requests yet"],
      ["Apps", "/api/apps", { ...nothing, apps: [] }, "No apps yet"],
      ["Providers", "/api/providers", { providers: [] }, "Can't reach the gateway"],
      ["People", "/api/people", {
        waiting: { people: [], total: 0, more: false },
        people: { people: [ADMIN], total: 1, more: false },
        everyone: { waiting: 0, people: 1, blocked: 0 },
        blocked: { people: [], total: 0, more: false },
      }, "Only you so far"],
      ["Audit", "/api/audit?timeframe=week", { total: 0, records: [] }, "Nothing has changed yet"],
    ];
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/audit/filters": [answer({ who: [], kinds: [], gateway: false })],
      ...Object.fromEntries(pages.map(([, address, data]) => [address, [reply(data)]])),
    });
    await openApp("/");

    for (const [name, , , box] of pages) {
      await follow(name);

      expect(screen.getAllByRole("heading", { level: 1 }).map((heading) => heading.textContent!.trim())).toEqual([name]);
      const said = how === "is empty" ? box : "Can't reach the gateway";
      expect(screen.getByRole("heading", { level: 2, name: said })).toBeInTheDocument();
    }
    vi.useRealTimers();
  });

  it.each([
    ["/apps/3", "App not found", refused(404, "not_found", "no such app")],
    ["/requests/abc", "Request not found", refused(404, "not_found", "no such request")],
    ["/requests/abc", "Can't reach the gateway", unreachable],
    ["/people/person?username=raj", "Person not found", refused(404, "not_found", "Nobody has this username")],
    ["/people/person?username=raj", "Can't reach the gateway", unreachable],
  ])("has the box's heading as the one title of %s: %s", async (address, name, reply) => {
    vi.useFakeTimers();
    gateway({
      "/api/me": [answer(ADMIN)],
      "/api/apps/3": [reply],
      "/api/requests/abc": [reply],
      "/api/people/person?username=raj": [reply],
    });

    await openApp(address);

    expect(screen.getAllByRole("heading", { level: 1 })).toEqual([screen.getByRole("heading", { name })]);
    vi.useRealTimers();
  });

  it("gives a viewer 5 pages, without People and Audit", () => {
    open(viewer);

    expect(menu().getAllByRole("link").map((link) => link.textContent)).toEqual(
      ALL_PAGES.filter((name) => name !== "People" && name !== "Audit")
    );
  });

  it.each([
    ["/people", "People", "Only admins can see people"],
    ["/People", "People", "Only admins can see people"],
    ["/people/person?username=raj", "People", "Only admins can see people"],
    ["/audit", "Audit", "Only admins can see the audit"],
  ])("tells a viewer who types %s that it's for admins", (address, name, text) => {
    open(viewer, address);

    expect(title()).toHaveTextContent(text);
    expect(whereAmI()).toHaveTextContent(name);
    expect(screen.queryByRole("link", { name })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Go to Live map" }));
    expect(title()).toHaveTextContent("Live map");
  });

  it.each(["/", "/no-such-page"])("shows the Live map at %s", (address) => {
    open(admin, address);

    expect(title()).toHaveTextContent("Live map");
  });

  it("shows the company, who I am and my role", () => {
    open(viewer);

    expect(screen.getByText("LLM Gateway")).toBeInTheDocument();
    expect(screen.getByText("Veridian Insights")).toBeInTheDocument();
    expect(screen.getByText("maria")).toBeInTheDocument();
    expect(screen.getByText("Viewer")).toBeInTheDocument();
  });

  it("logs out from the button in the sidebar", () => {
    const onLogOut = vi.fn();
    open(admin, "/", onLogOut);

    fireEvent.click(screen.getByRole("button", { name: "Log out" }));

    expect(onLogOut).toHaveBeenCalledOnce();
  });

  it("switches between dark and light, and keeps the choice", () => {
    open(admin);
    const toggle = screen.getByRole("switch", { name: "Dark theme" });

    fireEvent.click(toggle);
    expect(document.documentElement).not.toHaveClass("dark");
    expect(localStorage.getItem("gw-dark")).toBe("0");

    fireEvent.click(toggle);
    expect(document.documentElement).toHaveClass("dark");
    expect(localStorage.getItem("gw-dark")).toBe("1");
  });

  it.each([
    { name: "light when light was chosen", saved: "0", dark: false },
    { name: "dark when nothing was chosen", saved: null, dark: true },
  ])("starts $name, before anything is drawn", async ({ saved, dark }) => {
    if (saved) {
      localStorage.setItem("gw-dark", saved);
    }
    vi.resetModules();

    await import("./ThemeSwitch");

    expect(document.documentElement.classList.contains("dark")).toBe(dark);
  });
});
