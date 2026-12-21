import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

describe("Dashboard health screen", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows company name and gateway ok when backend responds", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "ok",
          company_name: "Veridian Insights",
          database: "ok",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    render(<App />);

    expect(await screen.findByText("Veridian Insights · gateway ok")).toBeInTheDocument();
    expect(screen.getByText("Database: ok")).toBeInTheDocument();
  });

  it("shows database down when backend reports database down", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "ok",
          company_name: "Veridian Insights",
          database: "down",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    render(<App />);

    expect(await screen.findByText("Veridian Insights · gateway ok")).toBeInTheDocument();
    expect(screen.getByText("Database: down")).toBeInTheDocument();
  });

  it("shows a clear error when the backend is stopped", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("Failed to fetch"));

    render(<App />);

    expect(
      await screen.findByText("Cannot reach the gateway. Make sure the backend is running.")
    ).toBeInTheDocument();
  });
});
