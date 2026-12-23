import { OverlayHost } from "@ui-sdk/react/overlays";
import { toast } from "@ui-sdk/react/toast";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import TestPage from "./TestPage";

function wait(ms: number) {
  return act(() => vi.advanceTimersByTimeAsync(ms));
}

async function press(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
  await wait(50);
}

/** The messages on screen. The screen reader's hidden copy of the text isn't one. */
function messages() {
  return [...document.querySelectorAll('[data-slot="toast"]')].map((toast) => toast.textContent);
}

beforeEach(() => {
  vi.useFakeTimers();
  // In the app, App.tsx mounts the host.
  render(
    <>
      <TestPage />
      <OverlayHost />
    </>
  );
});

afterEach(() => {
  act(() => toast.dismiss());
  vi.useRealTimers();
});

describe("Pop-up messages", () => {
  it("lets three messages in a row each go away by themselves", async () => {
    for (const number of [1, 2, 3]) {
      await press("Show a message");
      expect(messages()).toEqual([`Message ${number}`]);
      await wait(2500);
      expect(messages()).toEqual([]);
    }
  });

  it("replaces the old message with the new one, which gets its full time", async () => {
    await press("Show a message");
    await wait(1500);
    await press("Show a message");
    expect(messages()).toEqual(["Message 2"]);

    await wait(1500);
    expect(messages()).toEqual(["Message 2"]);
    await wait(1000);
    expect(messages()).toEqual([]);
  });

  it("reads the message out to a screen reader", async () => {
    await press("Show a message");
    await wait(500);

    const live = [...document.querySelectorAll("[aria-live]")].map((region) => region.textContent);
    expect(live.join(" ")).toContain("Message 1");
  });
});

describe("Are you sure? box", () => {
  async function ask() {
    await press("Delete something");
    return screen.getByRole("alertdialog", { name: "Delete Survey chat?" });
  }

  it("says what will happen, with Confirm and Cancel, and does nothing yet", async () => {
    const box = await ask();

    expect(box).toHaveAccessibleDescription("It can't be undone. Its key is cancelled.");
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm" })).toBeInTheDocument();
    expect(screen.getByText("Deleted 0 times")).toBeInTheDocument();
  });

  it("runs the action once on Confirm, even if Confirm is pressed twice", async () => {
    await ask();
    const confirmButton = screen.getByRole("button", { name: "Confirm" });
    fireEvent.click(confirmButton);
    fireEvent.click(confirmButton);
    await wait(500);

    expect(screen.getByText("Deleted 1 times")).toBeInTheDocument();
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("does nothing after Cancel", async () => {
    await ask();
    await press("Cancel");
    await wait(500);

    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(screen.getByText("Deleted 0 times")).toBeInTheDocument();
  });

  it("does nothing on Escape", async () => {
    const box = await ask();
    fireEvent.keyDown(box, { key: "Escape" });
    await wait(500);

    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(screen.getByText("Deleted 0 times")).toBeInTheDocument();
  });

  it("stays open, and does nothing, on a click outside", async () => {
    await ask();
    fireEvent.pointerDown(document.body);
    fireEvent.click(document.body);
    await wait(500);

    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(screen.getByText("Deleted 0 times")).toBeInTheDocument();
    await press("Cancel");
    await wait(500);
  });
});
