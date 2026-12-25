import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AlertSlider from "./AlertSlider";

function draw(monthly: string, alert: string) {
  const onChange = vi.fn();
  const element = (monthly: string, alert: string) => (
    <AlertSlider provider="openai" monthly={monthly} alert={alert} onChange={onChange} />
  );
  const view = render(element(monthly, alert));
  return { onChange, redraw: (monthly: string, alert: string) => view.rerender(element(monthly, alert)) };
}

const thumb = () => screen.getByRole<HTMLInputElement>("slider", { name: "OpenAI alert, part of the monthly amount" });
const drag = (part: number) => fireEvent.change(thumb(), { target: { value: String(part) } });

describe("the alert slider", () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each([
    ["5", 20, "1.00"],
    ["4.35", 7, "0.30"],
    ["1.15", 50, "0.58"], // half a cent goes up, where a float's 57.499… wouldn't
    ["0.29", 100, "0.29"],
  ])("writes %s's %i%% as %s, to the cent", (monthly, part, dollars) => {
    const { onChange } = draw(monthly, "");

    drag(part);

    expect(onChange).toHaveBeenCalledWith(dollars);
  });

  it("empties the box at its left end", () => {
    const { onChange } = draw("5", "1.00");

    drag(0);

    expect(onChange).toHaveBeenCalledWith("");
  });

  it("moves with the keyboard, one step of 1% at a time", () => {
    const { onChange } = draw("5", "1.00");

    fireEvent.keyDown(thumb(), { key: "ArrowRight" });

    expect(onChange).toHaveBeenCalledWith("1.05");
  });

  it.each([
    ["ArrowRight", "", "4.35"],
    ["ArrowLeft", "4.35", ""],
  ])("reaches the other end with %s on a monthly amount with cents", (key, from, to) => {
    function Box() {
      const [alert, setAlert] = useState(from);
      return (
        <>
          <AlertSlider provider="openai" monthly="4.35" alert={alert} onChange={setAlert} />
          <output data-testid="box">{alert}</output>
        </>
      );
    }
    render(<Box />);

    for (let step = 0; step < 100; step++) fireEvent.keyDown(thumb(), { key });

    expect(screen.getByTestId("box").textContent).toBe(to);
  });

  it("keeps an amount between two steps when a press on the thumb doesn't move", () => {
    // jsdom has no pointer events, and without their fields the slider takes no press.
    class Pointer extends MouseEvent {
      pointerId = 1;
      isPrimary = true;
    }
    vi.stubGlobal("PointerEvent", Pointer);
    const { onChange } = draw("5", "1.02");
    const onThumb = { button: 0, buttons: 1, clientX: 10, clientY: 10 };

    fireEvent.pointerDown(thumb().parentElement!, onThumb);
    fireEvent.pointerMove(thumb().parentElement!, onThumb);
    fireEvent.pointerUp(thumb().parentElement!, onThumb);

    expect(onChange).not.toHaveBeenCalled();
  });

  it("says the amount and its share, to the eye and to a screen reader", () => {
    draw("5", "1");

    expect(screen.getByText("$1.00 · 20% of the monthly amount")).toBeInTheDocument();
    expect(thumb()).toHaveValue("20");
    expect(thumb()).toHaveAttribute("aria-valuetext", "$1.00, 20% of the monthly amount");
    expect(screen.getByText("$5.00")).toBeInTheDocument();
  });

  it("says No alert for an empty box, at its left end", () => {
    draw("5", "");

    expect(thumb()).toHaveValue("0");
    expect(thumb()).toHaveAttribute("aria-valuetext", "No alert");
    expect(screen.queryByText(/of the monthly amount/)).not.toBeInTheDocument();
  });

  it("stays at its right end for an alert above the monthly amount, and says the real percentage", () => {
    const { onChange, redraw } = draw("5", "6");
    expect(thumb()).toHaveValue("100");
    expect(thumb()).toHaveAttribute("aria-valuetext", "$6.00, 120% of the monthly amount");

    redraw("4", "6"); // the thumb stays where it is, and what's said still follows

    expect(thumb()).toHaveAttribute("aria-valuetext", "$6.00, 150% of the monthly amount");
    expect(screen.getByText("$6.00 · 150% of the monthly amount")).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });

  it.each(["", "0", "0.00", "abc", "-5", "2000000"])("can't be moved with a monthly amount of '%s'", (monthly) => {
    draw(monthly, "1.00");

    expect(thumb()).toBeDisabled();
    expect(screen.queryByText(/of the monthly amount/)).not.toBeInTheDocument();
  });
});
