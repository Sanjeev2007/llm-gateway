import { toast } from "@ui-sdk/react/toast";
import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GatewayError } from "../api";
import * as popUps from "./PopUp";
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

const unreachable = new GatewayError("unreachable", "Can't reach the gateway", 0);

describe("Loading a page's data", () => {
  afterEach(() => {
    act(() => toast.dismiss());
    vi.restoreAllMocks();
  });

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

  it("keeps what's shown when it can't be loaded again, and says so", async () => {
    const said = vi.spyOn(popUps, "popUp");
    const { load, calls } = byHand();
    const { result } = open(load);
    await calls[0].answer("waiting");

    act(() => void result.current[1]());
    await calls[1].refuse(unreachable);

    expect(result.current[0]).toEqual({ state: "loaded", data: "waiting" });
    expect(said).toHaveBeenCalledWith("Couldn't load the page again. What you see may be out of date.");
  });

  it("says in one pop-up what an action did and that it can't be loaded again", async () => {
    const said = vi.spyOn(popUps, "popUp");
    const { load, calls } = byHand();
    const { result } = open(load);
    await calls[0].answer("waiting");

    act(() => void result.current[1]("The browser didn't let it be copied."));
    await calls[1].refuse(unreachable);

    expect(said).toHaveBeenCalledExactlyOnceWith(
      "The browser didn't let it be copied. The page couldn't be loaded again, so it may be out of date."
    );
  });

  it("says nothing once the page was left", async () => {
    const said = vi.spyOn(popUps, "popUp");
    const { load, calls } = byHand();
    const { result, unmount } = open(load);
    await calls[0].answer("waiting");

    act(() => void result.current[1]("Saved"));
    unmount();
    await calls[1].refuse(unreachable);

    expect(said).not.toHaveBeenCalled();
  });

  it("says it's gone when loading again finds nothing", async () => {
    const { load, calls } = byHand();
    const { result } = open(load);
    await calls[0].answer("raj");
    const gone = new GatewayError("not_found", "Nobody has this username", 404);

    act(() => void result.current[1]());
    await calls[1].refuse(gone);

    expect(result.current[0]).toEqual({ state: "failed", error: gone });
  });

  it("fails like a first load for another address", async () => {
    const first = byHand();
    const second = byHand();
    const { result, rerender } = open(first.load);
    await first.calls[0].answer("raj");

    rerender(second.load);
    await second.calls[0].refuse(unreachable);

    expect(result.current[0]).toEqual({ state: "failed", error: unreachable });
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
