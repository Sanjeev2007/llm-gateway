import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

function health(database: string) {
  return Response.json({ status: "ok", company_name: "Veridian Insights", database });
}

// The health screen only shows to an approved person.
function fetchAsApproved() {
  const fetch = vi.spyOn(globalThis, "fetch");
  fetch.mockResolvedValueOnce(
    Response.json({ username: "asha", role: "admin", status: "approved", company_name: "Veridian Insights" })
  );
  return fetch;
}

describe("Dashboard health screen", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows company name and gateway ok when backend responds", async () => {
    fetchAsApproved().mockResolvedValueOnce(health("ok"));

    render(<App />);

    expect(await screen.findByText("Veridian Insights · gateway ok")).toBeInTheDocument();
    expect(screen.getByText("Database: ok")).toBeInTheDocument();
  });

  it("shows database down when backend reports database down", async () => {
    fetchAsApproved().mockResolvedValueOnce(health("down"));

    render(<App />);

    expect(await screen.findByText("Veridian Insights · gateway ok")).toBeInTheDocument();
    expect(screen.getByText("Database: down")).toBeInTheDocument();
  });

  it("says it can't reach the gateway when the backend is stopped", async () => {
    fetchAsApproved().mockRejectedValueOnce(new TypeError("Failed to fetch"));

    render(<App />);

    expect(await screen.findByText("Can't reach the gateway")).toBeInTheDocument();
    expect(
      screen.getByText(
        "The dashboard couldn't load this page. Requests from apps may still be working. Check that the gateway is running, then try again."
      )
    ).toBeInTheDocument();
  });

  it("loads the page when Try again is pressed and the gateway is back", async () => {
    fetchAsApproved()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(health("ok"));

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Try again" }));

    expect(await screen.findByText("Veridian Insights · gateway ok")).toBeInTheDocument();
    expect(screen.queryByText("Can't reach the gateway")).not.toBeInTheDocument();
  });
});
