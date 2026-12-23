import type { GatewayError } from "../api";
import { isStale } from "./isStale";
import { popUp, popUpRefusal } from "./PopUp";

// Gets the message that was said, so that a page that can't be loaded again can say it once more.
type Then = (said?: string) => unknown;

/**
 * One change someone makes. Says `message` when it worked (a function, when only the answer tells what to
 * say), then does `then` (loads the page again), and gives whether it worked. A refusal is said instead.
 * The button that called this stays pending until the returned promise settles.
 */
export type Act = (call: () => Promise<unknown>, message?: string | (() => string), then?: Then) => Promise<boolean>;

/** `after` follows a change that worked, and `onStale` a refusal that says the page is out of date. */
export function useAct(after: Then, onStale: Then = after): Act {
  return async (call, message, then = after) => {
    try {
      await call();
    } catch (refusal) {
      popUpRefusal(refusal);
      // Not after other refusals: loading again would add a second pop-up when the gateway can't be reached.
      if (isStale(refusal)) {
        await onStale((refusal as GatewayError).message);
      }
      return false;
    }
    const said = typeof message === "function" ? message() : message;
    if (said) {
      popUp(said);
    }
    await then(said);
    return true;
  };
}
