import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { formatWhen } from "./formatWhen";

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
});
