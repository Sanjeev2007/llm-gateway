import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Me } from "./api";
import Shell from "./Shell";

const admin: Me = {
  username: "raj",
  role: "admin",
  status: "approved",
  company_name: "Veridian Insights",
};
const viewer: Me = { ...admin, username: "maria", role: "viewer" };

const ALL_PAGES = ["Live map", "Usage", "Requests", "Apps", "Companies", "People", "Audit"];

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

function whereAmI() {
  return screen.getByRole("navigation", { name: "Where you are" });
}

function title() {
  return screen.getByRole("heading", { level: 1 });
}

describe("Dashboard frame", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.add("dark");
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

  it("gives a viewer 6 pages, without Audit", () => {
    open(viewer);

    expect(menu().getAllByRole("link").map((link) => link.textContent)).toEqual(
      ALL_PAGES.filter((name) => name !== "Audit")
    );
  });

  it("doesn't show the audit to a viewer who types its address", () => {
    open(viewer, "/audit");

    expect(title()).toHaveTextContent("Only admins can see the audit");
    expect(screen.queryByText("Who did what and when. Kept forever.")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Go to Live map" }));
    expect(title()).toHaveTextContent("Live map");
  });

  it.each(["/", "/no-such-page"])("shows the Live map preview, with its label, at %s", (address) => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");

    open(admin, address);

    expect(title()).toHaveTextContent("Live map");
    expect(screen.getByText("Preview: example numbers")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Traffic now" })).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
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
