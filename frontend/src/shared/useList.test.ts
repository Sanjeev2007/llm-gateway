import { toast } from "@ui-sdk/react/toast";
import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GatewayError } from "../api";
import * as popUps from "./PopUp";
import { useList } from "./useList";

// Calls whose answers the test gives by hand, one per call.
function byHand() {
  const calls: { answer: (rows: string[]) => Promise<void>; refuse: () => Promise<void> }[] = [];
  const load = () =>
    new Promise<string[]>((resolve, reject) => {
      calls.push({
        answer: (rows) => act(async () => resolve(rows)),
        refuse: () => act(async () => reject(new GatewayError("unreachable", "Can't reach the gateway", 0))),
      });
    });
  return { load, calls };
}

const open = (load: () => Promise<string[]>) => renderHook((load) => useList(load), { initialProps: load });
type Result = ReturnType<typeof open>["result"];

const add = (shown: string[], next: string[]) => [...shown, ...next];

/** The rows on screen, or the state when there are none to show. */
const shown = ({ current }: Result) => (current.list.state === "loaded" ? current.list.data : current.list.state);

/** Presses "Load more": its answer is given through `more`. */
const loadMore = (result: Result, more: ReturnType<typeof byHand>) =>
  act(() => void result.current.loadMore(more.load, add));

async function opened() {
  const first = byHand();
  const view = open(first.load);
  await first.calls[0].answer(["a"]);
  return { ...view, first };
}

describe("A list that loads a page at a time", () => {
  afterEach(() => {
    act(() => toast.dismiss());
    vi.restoreAllMocks();
  });

  it("is loading only until its first answer", async () => {
    const first = byHand();
    const { result } = open(first.load);
    expect(shown(result)).toBe("loading");
    expect(result.current.asking).toBe(false);

    await first.calls[0].answer(["a"]);

    expect(shown(result)).toEqual(["a"]);
  });

  it("keeps what's shown while a new search is asked, and then starts at its first page", async () => {
    const { result, rerender } = await opened();
    const before = result.current.firstPage;
    const more = byHand();
    loadMore(result, more);
    await more.calls[0].answer(["b"]);
    const search = byHand();

    rerender(search.load);
    expect(shown(result)).toEqual(["a", "b"]);
    expect(result.current.asking).toBe(true);
    expect(result.current.firstPage).toBeNull(); // <LoadMore> can't be pressed
    await search.calls[0].answer(["x"]);

    expect(shown(result)).toEqual(["x"]);
    expect(result.current.asking).toBe(false);
    expect(result.current.firstPage).not.toBeNull();
    expect(result.current.firstPage).not.toBe(before);
  });

  it("drops a late answer to an older search", async () => {
    const { result, rerender } = await opened();
    const older = byHand();
    const newer = byHand();
    rerender(older.load);
    rerender(newer.load);

    await newer.calls[0].answer(["new"]);
    await older.calls[0].answer(["old"]);

    expect(shown(result)).toEqual(["new"]);
  });

  it("says when a new search can't be asked, and can try again", async () => {
    const { result, rerender } = await opened();
    const search = byHand();
    rerender(search.load);

    await search.calls[0].refuse();
    expect(shown(result)).toBe("failed");
    act(() => void result.current.reload());
    await search.calls[1].answer(["x"]);

    expect(shown(result)).toEqual(["x"]);
  });

  it("is loading, not still failed, while the search after a failed one is asked", async () => {
    const { result, rerender } = await opened();
    const failed = byHand();
    rerender(failed.load);
    await failed.calls[0].refuse();
    const next = byHand();

    rerender(next.load);
    expect(shown(result)).toBe("loading");
    await next.calls[0].answer(["x"]);

    expect(shown(result)).toEqual(["x"]);
  });

  it("adds each next page behind what's shown", async () => {
    const { result } = await opened();
    const more = byHand();
    const asked: string[][] = [];
    const firstPage = result.current.firstPage;
    const press = () => act(() => void result.current.loadMore((rows) => (asked.push(rows), more.load()), add));

    press();
    await more.calls[0].answer(["b"]);
    press();
    await more.calls[1].answer(["c"]);

    expect(shown(result)).toEqual(["a", "b", "c"]);
    expect(asked).toEqual([["a"], ["a", "b"]]);
    expect(result.current.firstPage).toBe(firstPage);
  });

  it("keeps both when two lists of one answer grow at the same time", async () => {
    const { result } = await opened();
    const one = byHand();
    const two = byHand();
    loadMore(result, one);
    loadMore(result, two);

    await two.calls[0].answer(["two"]);
    await one.calls[0].answer(["one"]);

    expect(shown(result)).toEqual(["a", "two", "one"]);
  });

  it("keeps the list and says why when Load more fails", async () => {
    const said = vi.spyOn(popUps, "popUpRefusal");
    const { result } = await opened();
    const more = byHand();

    loadMore(result, more);
    await more.calls[0].refuse();

    expect(shown(result)).toEqual(["a"]);
    expect(said).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ message: "Can't reach the gateway" }));
  });

  it.each(["answer", "refusal"])("drops a late %s to Load more of an older search", async (late) => {
    const said = vi.spyOn(popUps, "popUpRefusal");
    const { result, rerender } = await opened();
    const more = byHand();
    loadMore(result, more);
    const search = byHand();

    rerender(search.load);
    loadMore(result, more); // nothing is asked while the new search is
    expect(more.calls).toHaveLength(1);
    await (late === "answer" ? more.calls[0].answer(["b"]) : more.calls[0].refuse());
    expect(shown(result)).toEqual(["a"]);
    await search.calls[0].answer(["x"]);

    expect(shown(result)).toEqual(["x"]);
    expect(said).not.toHaveBeenCalled();
  });

  it("drops a Load more that was asked before the list was loaded again", async () => {
    const { result, first } = await opened();
    const more = byHand();
    loadMore(result, more);

    act(() => void result.current.reload());
    await first.calls[1].answer(["a again"]);
    await more.calls[0].answer(["b"]);

    expect(shown(result)).toEqual(["a again"]);
  });

  it("says nothing about Load more once the page was left", async () => {
    const said = vi.spyOn(popUps, "popUpRefusal");
    const { result, unmount } = await opened();
    const more = byHand();
    loadMore(result, more);

    unmount();
    await more.calls[0].refuse();

    expect(said).not.toHaveBeenCalled();
  });
});
