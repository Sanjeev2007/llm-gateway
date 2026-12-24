import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { LoadMore } from "./LoadMore";

const button = () => screen.getByRole("button", { name: "Load more" });
const press = () => act(async () => void fireEvent.click(button()));

describe("Load more", () => {
  it("can't be pressed twice while it's waiting, and can again on a new first page", async () => {
    const onPress = vi.fn(() => new Promise<void>(() => {}));
    const view = render(<LoadMore firstPage={1} onPress={onPress} />);
    await press();
    await press();
    expect(onPress).toHaveBeenCalledTimes(1);

    view.rerender(<LoadMore firstPage={2} onPress={onPress} />);
    await press();

    expect(onPress).toHaveBeenCalledTimes(2);
  });

  it("can't be pressed while a newer search is asked", async () => {
    const onPress = vi.fn(async () => {});
    const view = render(<LoadMore firstPage={null} onPress={onPress} />);
    expect(button()).toBeDisabled();
    await press();
    expect(onPress).not.toHaveBeenCalled();

    view.rerender(<LoadMore firstPage={2} onPress={onPress} />);

    expect(button()).toBeEnabled();
  });
});
