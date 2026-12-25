import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useTypingPause } from "./useTypingPause";

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

const pass = (ms: number) => act(() => vi.advanceTimersByTime(ms));
const draw = () => renderHook(({ typed }) => useTypingPause(typed, 500), { initialProps: { typed: "" } });

describe("waiting until typing stops", () => {
  it("is over after the given time without a change, and each change starts it again", () => {
    const { result, rerender } = draw();
    expect(result.current).toBe(true);

    rerender({ typed: "a" });
    pass(400);
    rerender({ typed: "ab" });
    pass(499);
    expect(result.current).toBe(false);
    pass(1);

    expect(result.current).toBe(true);
  });

  it("starts again when a change is taken back at once", () => {
    const { result, rerender } = draw();

    rerender({ typed: "a" });
    rerender({ typed: "" });

    expect(result.current).toBe(false);
  });
});
