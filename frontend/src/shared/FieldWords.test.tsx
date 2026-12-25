import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SearchBox } from "./SearchBox";
import { PEOPLE_FIELDS } from "./searchFields";

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

const pass = (ms: number) => act(() => vi.advanceTimersByTime(ms));

function draw(start = "") {
  const onSearch = vi.fn();
  const { container } = render(
    <SearchBox label="Search people" placeholder="" fields={PEOPLE_FIELDS} start={start} onSearch={onSearch} />
  );
  const box = screen.getByRole<HTMLInputElement>("textbox", { name: "Search people" });
  // As the browser does it: the text and the caret change, and then the box says so.
  const type = (value: string, caret = value.length, how: Partial<InputEventInit> = {}) => {
    fireEvent.input(box, { target: { value, selectionStart: caret, selectionEnd: caret }, ...how });
    pass(50); // the next frame, which draws the boxes
  };
  // One key, typed where the caret is. False: the key was stopped before it wrote anything.
  const key = (letter: string) => {
    const goes = fireEvent(
      box,
      new InputEvent("beforeinput", { bubbles: true, cancelable: true, inputType: "insertText", data: letter })
    );
    if (goes) {
      const { value, selectionStart: from, selectionEnd: to } = box;
      const next = value.slice(0, from!) + letter + value.slice(to!);
      type(next, from! + 1, { inputType: "insertText", data: letter });
    }
    return goes;
  };
  const keys = (text: string) => Array.from(text, key);
  const boxes = () => Array.from(container.querySelectorAll("mark"), (mark) => mark.textContent);
  const searched = () => onSearch.mock.calls.map(([words]) => words);
  return { box, container, type, key, keys, boxes, searched };
}

describe("a search box of a list with fields", () => {
  it("gives a field's word its capital as soon as the colon is typed, and draws a box around both", () => {
    const { box, type, boxes } = draw();
    type("name");
    expect(boxes()).toEqual([]);

    type("name:");

    expect(box).toHaveValue("Name:");
    expect(boxes()).toEqual(["Name:"]);
  });

  it("puts one space behind a typed colon, with the caret behind it", () => {
    const { box, keys } = draw();
    keys("name:");
    expect(box).toHaveValue("Name: ");
    expect(box.selectionStart).toBe(6);

    keys("raj");
    expect(box).toHaveValue("Name: raj");
  });

  it("puts it between a colon typed in the middle and the word behind, but not where there's one", () => {
    const { box, type, key } = draw();
    type("nameraj status sam", 4);
    key(":");
    expect(box).toHaveValue("Name: raj status sam");

    box.setSelectionRange(16, 16);
    key(":");
    expect(box).toHaveValue("Name: raj Status: sam");
  });

  it("doesn't double it when a space is typed too", () => {
    const { box, keys, key } = draw();
    keys("name:");
    expect(key(" ")).toBe(false);
    keys("raj");
    key(" "); // any other space is typed as always
    expect(box).toHaveValue("Name: raj ");
  });

  it("doesn't bring the space back after Backspace", () => {
    const { box, type, keys } = draw();
    keys("name:");
    type("Name:", 5, { inputType: "deleteContentBackward" });
    expect(box).toHaveValue("Name:");
    keys("raj");
    expect(box).toHaveValue("Name:raj");
  });

  it("adds no space to pasted or kept text, or to a full box", () => {
    const { box, type, key } = draw();
    type("name:", 5, { inputType: "insertFromPaste" });
    expect(box).toHaveValue("Name:");

    type("x".repeat(248) + " name"); // one short of the 254 the box takes
    key(":");
    expect(box.value.slice(-6)).toBe(" Name:");
  });

  it("searches once, for the same words with or without the space", () => {
    const { keys, type, searched } = draw();
    keys("name:");
    pass(500);
    type("Name:", 5, { inputType: "deleteContentBackward" });
    pass(500);
    expect(searched()).toEqual(["Name:"]);
  });

  it("has nothing scheduled while nothing changes, with an empty box or a field in it", () => {
    const { keys } = draw();
    pass(1000);
    expect(vi.getTimerCount()).toBe(0);

    keys("name:raj");
    pass(1000);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("corrects pasted text, with a box for each field and none for an unknown word", () => {
    const { box, type, boxes } = draw();
    type('ROLE:admin team:red status:"name:x"');
    expect(box).toHaveValue('Role:admin team:red Status:"name:x"');
    expect(boxes()).toEqual(["Role:", "Status:"]);
  });

  it("leaves the caret where it was, in the middle of the text", () => {
    const { box, type } = draw();
    type("role: raj", 5);
    expect(box).toHaveValue("Role: raj");
    expect([box.selectionStart, box.selectionEnd]).toEqual([5, 5]);
  });

  it("searches once for the corrected text, and not again for another capital", () => {
    const { type, searched } = draw();
    type("name:raj");
    pass(500);
    type("NAME:raj");
    pass(500);
    expect(searched()).toEqual(["Name:raj"]);
  });

  it("doesn't correct what was just undone, or a word that's still being composed", () => {
    const { box, type, boxes } = draw();
    type("name:", 5, { inputType: "historyUndo" });
    expect(box).toHaveValue("name:");
    expect(boxes()).toEqual(["name:"]); // the gateway still takes it as a field

    type("role:", 5, { isComposing: true });
    expect(box).toHaveValue("role:");

    fireEvent.compositionEnd(box);
    pass(50);
    expect(box).toHaveValue("Role:");
  });

  it("shows a kept search written right, without searching it again", () => {
    const { box, boxes, searched } = draw("email:raj");
    pass(1000);
    expect(box).toHaveValue("Email:raj");
    expect(boxes()).toEqual(["Email:"]);
    expect(searched()).toEqual([]);
  });

  it("takes the boxes away when the text is cleared, and hides them from screen readers", async () => {
    const { box, container, type, boxes } = draw();
    type("name:raj");
    expect(container.querySelector(".field-words")).toHaveAttribute("aria-hidden", "true");

    box.value = ""; // without an event, and then the attribute, as React does when the Live map's box is cleared
    box.setAttribute("value", "");
    await act(() => vi.advanceTimersByTimeAsync(50)); // the observer of the attribute hears of it in between

    expect(boxes()).toEqual([]);
  });

  it("has nothing added on a list without fields, as Requests and Audit", () => {
    const { container } = render(<SearchBox label="Search requests" placeholder="" onSearch={() => {}} />);
    const box = screen.getByRole("textbox", { name: "Search requests" });
    fireEvent.input(box, { target: { value: "name:raj" } });
    expect(box).toHaveValue("name:raj");
    expect(container.querySelector(".field-words")).toBeNull();
  });
});
