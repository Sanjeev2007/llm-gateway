import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SearchBox } from "./SearchBox";

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

const pass = (ms: number) => act(() => vi.advanceTimersByTime(ms));

function draw() {
  const heard = { onSearch: vi.fn(), onType: vi.fn(), onEnter: vi.fn() };
  render(<SearchBox label="Search apps" placeholder="By name" {...heard} />);
  const box = screen.getByRole("textbox", { name: "Search apps" });
  const type = (value: string) => fireEvent.change(box, { target: { value } });
  const enter = () => fireEvent.submit(box);
  const searched = () => heard.onSearch.mock.calls.map(([words]) => words);
  return { ...heard, box, type, enter, searched };
}

describe("a list's search box", () => {
  it("searches half a second after typing stops, without the spaces around it", () => {
    const { type, searched } = draw();
    pass(1000);
    type("ra");
    pass(400);
    type(" raj ");
    pass(499);
    expect(searched()).toEqual([]);

    pass(1);

    expect(searched()).toEqual(["raj"]);
  });

  it("searches at once when it's emptied, and only once", () => {
    const { type, searched } = draw();
    type("raj");
    pass(500);

    type("  ");
    expect(searched()).toEqual(["raj", ""]);
    type("");
    pass(500);

    expect(searched()).toEqual(["raj", ""]);
  });

  it("doesn't search for a box emptied before anything was searched", () => {
    const { type, searched } = draw();
    type("r");
    type("");
    pass(500);
    expect(searched()).toEqual([]);
  });

  it("searches at once on Enter, and not the same text again", () => {
    const { type, enter, searched, onEnter } = draw();
    type("raj");

    enter();
    expect(searched()).toEqual(["raj"]);
    pass(500);
    enter();
    type("raj ");
    pass(500);

    expect(searched()).toEqual(["raj"]);
    expect(onEnter.mock.calls).toEqual([["raj"], ["raj"]]);
  });

  it("tells of every change at once", () => {
    const { type, onType } = draw();
    type("8");
    type("8f ");
    type("");
    expect(onType.mock.calls).toEqual([["8"], ["8f "], [""]]);
  });

  it("has a box the browser doesn't keep or spell-check, as long as the gateway takes", () => {
    const { box } = draw();
    expect(box).toHaveAttribute("placeholder", "By name");
    expect(box).toHaveAttribute("autocomplete", "off");
    expect(box).toHaveAttribute("spellcheck", "false");
    expect(box).toHaveAttribute("maxlength", "254");
  });
});
