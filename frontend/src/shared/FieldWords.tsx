import { useEffect, useRef, type RefObject } from "react";
import { fieldWords, type SearchFields } from "./searchFields";
import "./FieldWords.css";

// What of the box's look decides where a letter ends up.
const TYPE = [
  "font-family",
  "font-size",
  "font-weight",
  "font-style",
  "font-stretch",
  "font-variation-settings",
  "font-feature-settings",
  "font-kerning",
  "letter-spacing",
  "word-spacing",
  "text-indent",
  "text-transform",
];
const ROOM = 5; // beside the text, so that the small box of a word at the start or end isn't cut off

/**
 * Gives the field words of a search box their capital, and draws a small box around each, with its colon.
 * A colon that's typed gets a space behind it, which is the small box's room there.
 * Goes right behind the box, which stays a plain text box: the small boxes are on a layer over it that holds the
 * same text, unseen.
 */
export function FieldWords({ input, fields }: { input: RefObject<HTMLInputElement | null>; fields: SearchFields }) {
  const layer = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const box = input.current!;

    let later: ReturnType<typeof setTimeout>;
    // `colon`: where a colon was just typed.
    function correct(colon: number) {
      for (const { at, word } of fieldWords(box.value, fields)) {
        const end = at + word.length;
        const full = box.maxLength >= 0 && box.value.length >= box.maxLength;
        if (end === colon && !full && !/\s/.test(box.value.charAt(end + 1))) replace(box, at, end + 1, `${word}: `);
        else if (!box.value.startsWith(word, at)) replace(box, at, end, word);
      }
    }
    function typed(event: Event) {
      const { inputType, isComposing, data } = event as InputEvent;
      // What was just undone or redone stays as it is. Undoing a correction leaves the word selected, and typing
      // on would replace it, so the caret goes behind its colon.
      if (inputType?.startsWith("history")) {
        const { selectionStart: from, selectionEnd: to } = box;
        const found = fieldWords(box.value, fields).find(({ at }) => at === from);
        const end = found ? found.at + found.word.length : -1;
        if (to === end || to === end + 1) box.setSelectionRange(end + 1, end + 1);
      } else if (!isComposing) {
        const colon = inputType === "insertText" && data === ":" ? box.selectionStart! - 1 : -1;
        // Once the typing is done: Safari's engine loses its undo history over a change made in the middle of it.
        later = setTimeout(correct, 0, colon);
      }
    }
    // A field word has its space already, so one more that's typed there is left out.
    function typing(event: InputEvent) {
      const { selectionStart: from, selectionEnd: to } = box;
      if (event.data !== " " || from !== to || box.value.charAt(from! - 1) !== " ") return;
      if (fieldWords(box.value, fields).some(({ at, word }) => at + word.length + 2 === from)) event.preventDefault();
    }

    // Drawn only when something changes, once for all that changes before the next frame.
    let frame = 0;
    function redraw() {
      frame ||= requestAnimationFrame(() => {
        frame = 0;
        drawBoxes(layer.current!, box, fields);
      });
    }
    box.addEventListener("beforeinput", typing);
    box.addEventListener("input", typed);
    box.addEventListener("compositionend", typed);
    box.addEventListener("input", redraw);
    box.addEventListener("scroll", redraw); // the text moved sideways
    // Text that was set without typing, as when the box is cleared: React then writes this attribute too.
    const written = new MutationObserver(redraw);
    written.observe(box, { attributeFilter: ["value"] });
    const sized = window.ResizeObserver && new ResizeObserver(redraw);
    sized?.observe(box);
    document.fonts?.addEventListener("loadingdone", redraw);
    redraw();

    return () => {
      box.removeEventListener("beforeinput", typing);
      box.removeEventListener("input", typed);
      box.removeEventListener("compositionend", typed);
      box.removeEventListener("input", redraw);
      box.removeEventListener("scroll", redraw);
      written.disconnect();
      sized?.disconnect();
      document.fonts?.removeEventListener("loadingdone", redraw);
      clearTimeout(later);
      cancelAnimationFrame(frame);
    };
  }, [input, fields]);

  return <div ref={layer} className="field-words" aria-hidden="true" />;
}

// Writes `text` over what's from `from` to `to`, the same letters with perhaps a space behind, and leaves the
// caret at its letter.
function replace(box: HTMLInputElement, from: number, to: number, text: string) {
  const { selectionStart, selectionEnd, selectionDirection } = box;
  const moved = (place: number | null) => (place! >= to ? place! + text.length - (to - from) : place!);
  box.setSelectionRange(from, to);
  // Typed in as far as the browser is concerned, so that undo still works. Setting the value would end that.
  if (document.activeElement !== box || !document.execCommand?.("insertText", false, text)) {
    box.setRangeText(text);
    box.dispatchEvent(new Event("input", { bubbles: true })); // or React wouldn't hear of it
  }
  box.setSelectionRange(moved(selectionStart), moved(selectionEnd), selectionDirection ?? undefined);
}

function drawBoxes(layer: HTMLDivElement, box: HTMLInputElement, fields: SearchFields) {
  const found = fieldWords(box.value, fields);
  layer.hidden = !found.length;
  if (!found.length) return layer.replaceChildren();

  const text = document.createElement("span");
  let end = 0;
  let last: HTMLElement | undefined;
  for (const { at, word } of found) {
    const mark = document.createElement("mark");
    mark.textContent = box.value.slice(at, at + word.length + 1);
    // With no space behind, the small box ends nearly at the colon.
    if (!/\s/.test(box.value.charAt(at + word.length + 1))) mark.classList.add("no-room");
    // Two with only a space between them take less of it each, so that they don't touch.
    if (last && at === end + 1) {
      last.classList.add("close-after");
      mark.classList.add("close-before");
    }
    text.append(box.value.slice(end, at), mark);
    end = at + word.length + 1;
    last = mark;
  }
  text.append(box.value.slice(end));

  const look = getComputedStyle(box);
  for (const name of TYPE) text.style.setProperty(name, look.getPropertyValue(name));
  const left = parseFloat(look.paddingLeft) || 0;
  const right = parseFloat(look.paddingRight) || 0;
  Object.assign(layer.style, {
    left: `${box.offsetLeft + box.clientLeft + left - ROOM}px`,
    top: `${box.offsetTop}px`,
    width: `${box.clientWidth - left - right + 2 * ROOM}px`,
    height: `${box.offsetHeight}px`,
    lineHeight: `${box.offsetHeight}px`,
    padding: `0 ${ROOM}px`,
  });
  text.style.transform = `translateX(${-box.scrollLeft}px)`;
  layer.replaceChildren(text);
}
