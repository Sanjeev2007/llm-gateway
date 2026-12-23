import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { formatAgo, formatDay, formatFullTime, formatWhen } from "./formatWhen";

// Built from local time, so that the tests pass in every time zone.
const iso = (...parts: [number, number, number, number, number]) => new Date(...parts).toISOString();

describe("A date and time", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 11, 23));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("leaves out this year", () => {
    expect(formatWhen(iso(2026, 11, 20, 14, 30))).toBe("20 Dec 14:30");
  });

  it("shows another year", () => {
    expect(formatWhen(iso(2025, 8, 5, 9, 5))).toBe("5 Sep 2025 09:05");
  });

  it("gives a day of the gateway's calendar as it is, with the year", () => {
    expect(formatDay("2026-11-23")).toBe("23 Nov 2026");
    expect(formatDay("2027-01-01")).toBe("1 Jan 2027");
  });

  it("gives the full time with the year and seconds", () => {
    expect(formatFullTime(new Date(2026, 11, 3, 9, 5, 7).toISOString())).toBe("3 Dec 2026, 09:05:07");
  });

  it.each([
    [-5, "0 s ago"],
    [59, "59 s ago"],
    [60, "1 min ago"],
    [3599, "59 min ago"],
    [3600, "1 h ago"],
    [86399, "23 h ago"],
    [86400, "yesterday"],
    [172800, "2 days ago"],
  ])("says how long ago %i seconds is: %s", (seconds, shown) => {
    expect(formatAgo(new Date(Date.now() - seconds * 1000).toISOString())).toBe(shown);
  });
});
