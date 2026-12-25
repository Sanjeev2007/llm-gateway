import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LoopLight, REST_MS } from "./LoopLight";

beforeEach(() => {
  vi.useFakeTimers();
  // jsdom can't animate. This stands in for the browser's part: the light's strips and its fades.
  Element.prototype.animate = vi.fn(() => ({}) as Animation);
  // Nor does it lay anything out. As in a browser, what's hidden or off the page has no size.
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
    const size = this.isConnected && !this.closest("[hidden]") ? 100 : 0;
    return { left: 0, top: 0, width: size, height: size } as DOMRect;
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  delete (Element.prototype as Partial<Element>).animate;
  delete (window as Partial<Window>).matchMedia;
});

const pass = (ms: number) => act(() => vi.advanceTimersByTime(ms));
const lights = () => document.querySelectorAll(".loop");

function draw() {
  const page = render(
    <>
      <input data-slot="input" aria-label="Name" />
      <div className="tbl">
        <table>
          <tbody>
            <tr>
              <td>Invoice helper</td>
            </tr>
            <tr>
              <td>Survey chat</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div className="tbl">
        <table>
          <tbody>
            <tr>
              <td colSpan={2}>No developers.</td>
            </tr>
          </tbody>
        </table>
      </div>
      <LoopLight />
    </>
  );
  const box = screen.getByRole("textbox", { name: "Name" });
  const rowOf = (text: string) => screen.getByText(text).closest("tr")!;
  const restOn = (text: string) => fireEvent.pointerOver(screen.getByText(text));
  return { page, box, rowOf, restOn };
}

describe("the light that circles", () => {
  it("starts on a row once the pointer has rested there", () => {
    const { rowOf, restOn } = draw();
    restOn("Invoice helper");
    pass(REST_MS - 1);
    expect(lights()).toHaveLength(0);

    pass(1);

    expect(lights()).toHaveLength(1);
    expect(rowOf("Invoice helper")).toHaveAttribute("data-lit");
  });

  it("starts nothing while the pointer passes over rows", () => {
    const { restOn } = draw();
    for (const row of ["Invoice helper", "Survey chat", "Invoice helper", "Survey chat"]) {
      restOn(row);
      pass(REST_MS - 100);
    }

    expect(lights()).toHaveLength(0);
  });

  it("is on one row at a time", () => {
    const { rowOf, restOn } = draw();
    restOn("Invoice helper");
    pass(REST_MS);

    restOn("Survey chat");
    pass(REST_MS);

    expect(rowOf("Invoice helper")).not.toHaveAttribute("data-lit");
    expect(rowOf("Survey chat")).toHaveAttribute("data-lit");
    expect(document.querySelectorAll("[data-lit]")).toHaveLength(1);
  });

  it("leaves a row when the pointer leaves the window", () => {
    const { restOn } = draw();
    restOn("Invoice helper");
    pass(REST_MS);

    fireEvent.pointerOut(screen.getByText("Invoice helper"), { relatedTarget: null });

    expect(document.querySelector("[data-lit]")).toBeNull();
  });

  it("leaves a row that says there's nothing to list", () => {
    const { restOn } = draw();
    restOn("No developers.");
    pass(REST_MS);

    expect(lights()).toHaveLength(0);
  });

  it("circles a box from the moment it's selected until it's left", () => {
    const { box } = draw();
    act(() => box.focus());
    expect(lights()).toHaveLength(1);
    expect(box).toHaveAttribute("data-lit");

    act(() => box.blur());

    expect(box).not.toHaveAttribute("data-lit");
  });

  it("goes with a box that's taken off the page", () => {
    draw();
    const box = document.body.appendChild(document.createElement("input")); // one React doesn't have to remove
    box.dataset.slot = "input";
    act(() => box.focus());

    box.remove();
    pass(200);

    expect(lights()).toHaveLength(0);
  });

  it("goes at once, with its timer, when what's lit gets hidden", () => {
    const { rowOf, restOn } = draw();
    restOn("Invoice helper");
    pass(REST_MS);

    rowOf("Invoice helper").closest(".tbl")!.setAttribute("hidden", "");
    pass(200);

    expect(lights()).toHaveLength(0);
    expect(rowOf("Invoice helper")).not.toHaveAttribute("data-lit");
    expect(vi.getTimerCount()).toBe(0);
  });

  it("starts none on a row that's hidden by the time its rest is over", () => {
    const { rowOf, restOn } = draw();
    restOn("Invoice helper");
    rowOf("Invoice helper").closest(".tbl")!.setAttribute("hidden", "");

    pass(REST_MS);

    expect(lights()).toHaveLength(0);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("doesn't run with reduced motion, so the box keeps its still edge", () => {
    window.matchMedia = vi.fn((query: string) => ({ matches: query.includes("reduced-motion") }) as MediaQueryList);
    const { box, restOn } = draw();

    act(() => box.focus());
    restOn("Invoice helper");
    pass(REST_MS);

    expect(lights()).toHaveLength(0);
    expect(box).not.toHaveAttribute("data-lit"); // LoopLight.css draws the edge of a box without it
  });

  it("doesn't run where nothing can be animated", () => {
    delete (Element.prototype as Partial<Element>).animate;
    const { box } = draw();

    act(() => box.focus());

    expect(lights()).toHaveLength(0);
    expect(box).not.toHaveAttribute("data-lit");
  });

  it("isn't started by a finger", () => {
    draw();
    const touch = new MouseEvent("pointerover", { bubbles: true });
    Object.defineProperty(touch, "pointerType", { value: "touch" });
    fireEvent(screen.getByText("Invoice helper"), touch);
    pass(REST_MS);

    expect(lights()).toHaveLength(0);
  });

  it("leaves nothing behind when it's taken away", () => {
    const { page, box, restOn } = draw();
    act(() => box.focus());
    restOn("Invoice helper");
    pass(REST_MS);
    restOn("Survey chat"); // one light is fading out, another is about to start
    const table = screen.getByText("Survey chat").closest(".tbl")!;
    const kept = document.body.appendChild(table.cloneNode(true) as HTMLElement); // outlives the unmount

    page.unmount();
    fireEvent.pointerOver(kept.querySelector("td")!);

    expect(lights()).toHaveLength(0);
    expect(vi.getTimerCount()).toBe(0);
    kept.remove();
  });
});
