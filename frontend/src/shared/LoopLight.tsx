// A thin light that circles the selected text box, the table's row the pointer rests on, and the log-in button.
// It's mounted once, at the root, and listens there for every page and dialog, so no screen has to know of it.
import { useEffect } from "react";
import { drawRing, type Outline } from "./loopRing";
import "./LoopLight.css";

const PACE = { box: 64, button: 64, row: 70 }; // px a second
const ROW_LIGHT_EVERY = 1150; // px: a row is long, so it gets one light for about this much of its outline
export const REST_MS = 1500; // the pointer rests on a row this long before its light starts
const FOLLOW_MS = 150; // how often a light checks whether what it circles has moved, grown or gone
const FADE_IN_MS = 900;
const FADE_OUT_MS = 600;

// Every box to type in. LoopLight.css names the same ones.
const BOX = ["input", "combobox-input", "date-picker-input", "password-input-control"]
  .map((slot) => `[data-slot="${slot}"]`)
  .join();
const BUTTON = '.auth-card [data-slot="button"][data-variant="solid"]';
// A table's rows, but for a lone one that says there's nothing to list.
const ROW = ".tbl tbody tr:not(:only-child:has(> td[colspan]))";
// What scrolls or lies over the page: the light goes inside it, so that it scrolls, is cut and stacks with it.
const HOSTS = '.tbl, [data-slot="dialog-content"], [data-slot="alert-dialog-content"]';

type Kind = keyof typeof PACE;

// With less motion asked for, on a touch screen, or in a browser that can't animate, there's no light. A selected
// box then keeps the still bright edge of LoopLight.css.
function cannotRun() {
  return !("animate" in Element.prototype) || !!window.matchMedia?.("(prefers-reduced-motion: reduce), (hover: none)").matches;
}

// Off the page, or hidden by `display: none` on it or around it, as in a closed list: there's nothing to circle.
function hasSize(target: HTMLElement) {
  const { width, height } = target.getBoundingClientRect();
  return width > 0 && height > 0;
}

function outlineOf(target: HTMLElement, host: HTMLElement, kind: Kind): Outline {
  const rect = target.getBoundingClientRect();
  const hostRect = host.getBoundingClientRect();
  // Where the host's own coordinates start on the screen. The body's are the page's.
  const left = host === document.body ? -window.scrollX : hostRect.left + host.clientLeft - host.scrollLeft;
  const top = host === document.body ? -window.scrollY : hostRect.top + host.clientTop - host.scrollTop;
  const x = rect.left - left;
  const y = rect.top - top;

  if (kind === "row") {
    // Just inside the row. The last row of a table that ends its card follows the card's round corner.
    const last = !target.nextElementSibling;
    const corner = last ? parseFloat(getComputedStyle(host).borderBottomLeftRadius) || 0 : 0;
    const low = Math.max(8, corner - 1);
    return { x: x + 1, y: y + 1, w: rect.width - 2, h: rect.height - (last ? 2 : 3), radii: [8, 8, low, low] };
  }
  // On a box's own 1px edge. Around a button, with a gap, or it would be lost on its colour.
  const out = kind === "button" ? 2 : -0.5;
  const style = getComputedStyle(target);
  const radii = [
    style.borderTopLeftRadius,
    style.borderTopRightRadius,
    style.borderBottomRightRadius,
    style.borderBottomLeftRadius,
  ].map((radius) => (parseFloat(radius) || 0) + out);
  return { x: x - out, y: y - out, w: rect.width + 2 * out, h: rect.height + 2 * out, radii };
}

/** One light around `target`. Returns how to end it: softly, or at once. Nothing when it can't run. */
function light(target: HTMLElement, kind: Kind) {
  if (cannotRun() || !hasSize(target)) return;
  const host = target.closest<HTMLElement>(HOSTS) ?? document.body;
  const ring = host.appendChild(document.createElement("div"));
  ring.className = "loop";
  ring.setAttribute("aria-hidden", "true");
  target.dataset.lit = ""; // LoopLight.css then takes the still edge and the focus ring away
  let drawn = "";
  let timer: ReturnType<typeof setInterval> | undefined;

  // Scrolling needs no script, but typing, an error line, a list that loads more or a dialog that opens can move
  // or resize what's circled. It's drawn again only when it has.
  function follow() {
    if (!hasSize(target) || cannotRun()) return end(false);
    const outline = outlineOf(target, host, kind);
    const now = JSON.stringify(outline);
    if (now !== drawn) {
      drawn = now;
      drawRing(ring, outline, PACE[kind], kind === "row" ? ROW_LIGHT_EVERY : Infinity);
    }
  }

  function end(softly: boolean) {
    clearInterval(timer);
    delete target.dataset.lit;
    if (!softly) return ring.remove();
    ring.animate({ opacity: 0 }, { duration: FADE_OUT_MS, fill: "forwards" }).onfinish = () => ring.remove();
  }

  follow();
  ring.animate({ opacity: [0, 1] }, FADE_IN_MS);
  // Started last, so that a first draw that fails leaves no timer running. The browser draws nothing on a hidden
  // page, and nothing is measured there.
  timer = setInterval(() => document.hidden || follow(), FOLLOW_MS);
  return { end };
}

// A place for one light at a time. Moving it ends the light it had, softly, and starts the next, after a row's rest.
function onePlace() {
  let at: HTMLElement | null = null;
  let shown: ReturnType<typeof light>;
  let wait: ReturnType<typeof setTimeout> | undefined;

  return {
    holds: (element: Node) => !!at?.contains(element),
    move(next: HTMLElement | null, kind: Kind) {
      if (next === at) return;
      at = next;
      clearTimeout(wait);
      shown?.end(true);
      shown = undefined;
      if (!next) return;
      const start = () => (shown = light(next, kind));
      if (kind === "row") wait = setTimeout(start, REST_MS);
      else start();
    },
    clear() {
      clearTimeout(wait);
      shown?.end(false);
    },
  };
}

// Listens for focus and the pointer. There are two places for a light: the selected box, and the one row or button
// that's pointed at (or, a button, reached by keyboard). Returns how to take it all away again.
function lightUpWhatIsSelected() {
  const selected = onePlace();
  const other = onePlace();
  let pointed: HTMLElement | null = null;
  let keyed: HTMLElement | null = null;

  function moveOther() {
    const next = pointed ?? keyed;
    other.move(next, next?.matches(ROW) ? "row" : "button");
  }

  function pointAt(event: PointerEvent) {
    if (event.pointerType === "touch") return;
    pointed = (event.target as Element).closest<HTMLElement>(`${ROW}, ${BUTTON}`);
    moveOther();
  }

  function leaveWindow(event: PointerEvent) {
    if (!event.relatedTarget) {
      pointed = null;
      moveOther();
    }
  }

  function focus({ target }: FocusEvent) {
    if (!(target instanceof HTMLElement)) return;
    if (target.matches(BOX)) {
      // A password's box is what holds its input and the eye.
      selected.move(target.closest<HTMLElement>('[data-slot="password-input"]') ?? target, "box");
    } else if (target.matches(BUTTON) && target.matches(":focus-visible")) {
      keyed = target;
      moveOther();
    }
  }

  function blur({ target }: FocusEvent) {
    if (selected.holds(target as Node)) selected.move(null, "box");
    if (target === keyed) {
      keyed = null;
      moveOther();
    }
  }

  const listening = new AbortController();
  const { signal } = listening;
  document.addEventListener("pointerover", pointAt, { signal });
  document.addEventListener("pointerout", leaveWindow, { signal });
  document.addEventListener("focusin", focus, { signal });
  document.addEventListener("focusout", blur, { signal });

  return () => {
    listening.abort();
    selected.clear();
    other.clear();
    document.querySelectorAll(".loop").forEach((ring) => ring.remove()); // any still fading out
  };
}

export function LoopLight() {
  useEffect(lightUpWhatIsSelected, []);
  return null;
}
