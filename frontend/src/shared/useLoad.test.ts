import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { GatewayError } from "../api";
import { useLoad } from "./useLoad";

// A load whose answers the test gives by hand, one per call.
function byHand() {
  const calls: { answer: (data: string) => Promise<void>; refuse: (error: Error) => Promise<void> }[] = [];
  const load = () =>
    new Promise<string>((resolve, reject) => {
      calls.push({
        answer: (data) => act(async () => resolve(data)),
        refuse: (error) => act(async () => reject(error)),
      });
    });
  return { load, calls };
}

const open = (load: () => Promise<string>) => renderHook((load) => useLoad(load), { initialProps: load });

describe("Loading a page's data", () => {
  it("is loading until the answer comes", async () => {
    const { load, calls } = byHand();
    const { result } = open(load);
    expect(result.current[0]).toEqual({ state: "loading" });

    await calls[0].answer("raj");

    expect(result.current[0]).toEqual({ state: "loaded", data: "raj" });
  });

  it("gives the page the gateway's refusal", async () => {
    const { load, calls } = byHand();
    const { result } = open(load);
    const refusal = new GatewayError("not_found", "Nobody has this username", 404);

    await calls[0].refuse(refusal);

    expect(result.current[0]).toEqual({ state: "failed", error: refusal });
  });

  it("keeps what's shown while loading again after an action", async () => {
    const { load, calls } = byHand();
    const { result } = open(load);
    await calls[0].answer("waiting");

    act(() => void result.current[1]());
    expect(result.current[0]).toEqual({ state: "loaded", data: "waiting" });
    await calls[1].answer("approved");

    expect(result.current[0]).toEqual({ state: "loaded", data: "approved" });
  });

  it("ignores an answer that comes after a newer one", async () => {
    const { load, calls } = byHand();
    const { result } = open(load);
    act(() => void result.current[1]());

    await calls[1].answer("new");
    await calls[0].answer("old");

    expect(result.current[0]).toEqual({ state: "loaded", data: "new" });
  });

  it("is loading again for other data, and ignores the old data's late answer", async () => {
    const first = byHand();
    const second = byHand();
    const { result, rerender } = open(first.load);
    await first.calls[0].answer("raj");
    const oldReload = result.current[1];

    rerender(second.load);
    expect(result.current[0]).toEqual({ state: "loading" });
    // An action started on the first page finishes now: it must load what's on screen.
    act(() => void oldReload());
    await second.calls[0].answer("late");
    expect(result.current[0]).toEqual({ state: "loading" });
    await second.calls[1].answer("maria");

    expect(result.current[0]).toEqual({ state: "loaded", data: "maria" });
  });
});
