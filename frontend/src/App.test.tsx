import { fireEvent, render, screen } from "@testing-library/react";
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

  it("says it can't reach the gateway when the backend is stopped", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("Failed to fetch"));

    render(<App />);

    expect(await screen.findByText("Can't reach the gateway")).toBeInTheDocument();
    expect(
      screen.getByText(
        "The dashboard couldn't load this page. Requests from apps may still be working. Check that the gateway is running, then try again."
      )
    ).toBeInTheDocument();
  });

  it("loads the page when Try again is pressed and the gateway is back", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(
        Response.json({ status: "ok", company_name: "Veridian Insights", database: "ok" })
      );

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Try again" }));

    expect(await screen.findByText("Veridian Insights · gateway ok")).toBeInTheDocument();
    expect(screen.queryByText("Can't reach the gateway")).not.toBeInTheDocument();
  });
});
