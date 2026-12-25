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
const ROOM = 3; // around the text, so that the first word's box isn't cut off

/**
 * Gives the field words of a search box their capital, and draws a small box around each, with its colon.
 * Goes right behind the box, which stays a plain text box: the small boxes are on a layer over it that holds the
 * same text, unseen.
 */
export function FieldWords({ input, fields }: { input: RefObject<HTMLInputElement | null>; fields: SearchFields }) {
  const layer = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const box = input.current!;

    let later: ReturnType<typeof setTimeout>;
    function correct() {
      for (const { at, word } of fieldWords(box.value, fields)) {
        if (!box.value.startsWith(word, at)) replace(box, at, word);
      }
    }
    function typed(event: Event) {
      const { inputType, isComposing } = event as InputEvent;
      // What was just undone or redone stays as it is. Undoing a capital leaves the word selected, and typing on
      // would replace it, so the caret goes behind its colon.
      if (inputType?.startsWith("history")) {
        const { selectionStart: from, selectionEnd: to } = box;
        if (fieldWords(box.value, fields).some(({ at, word }) => at === from && at + word.length === to)) {
          box.setSelectionRange(to! + 1, to! + 1);
        }
      } else if (!isComposing) {
        // Once the typing is done: Safari's engine loses its undo history over a change made in the middle of it.
        later = setTimeout(correct);
      }
    }
    box.addEventListener("input", typed);
    box.addEventListener("compositionend", typed);

    // Each frame, because the text can change and move sideways without an event, as when the box is cleared.
    let drawn = "";
    let frame = requestAnimationFrame(function draw() {
      frame = requestAnimationFrame(draw);
      const now = [box.value, box.scrollLeft, box.offsetLeft, box.offsetTop, box.clientWidth].join("\n");
      if (now !== drawn) {
        drawn = now;
        drawBoxes(layer.current!, box, fields);
      }
    });

    return () => {
      box.removeEventListener("input", typed);
      box.removeEventListener("compositionend", typed);
      clearTimeout(later);
      cancelAnimationFrame(frame);
    };
  }, [input, fields]);

  return <div ref={layer} className="field-words" aria-hidden="true" />;
}

// Puts `word` over the letters at `at`, which are the same word, and leaves the caret where it was.
function replace(box: HTMLInputElement, at: number, word: string) {
  const { selectionStart, selectionEnd, selectionDirection } = box;
  box.setSelectionRange(at, at + word.length);
  // Typed in as far as the browser is concerned, so that undo still works. Setting the value would end that.
  if (document.activeElement !== box || !document.execCommand?.("insertText", false, word)) {
    box.setRangeText(word);
    box.dispatchEvent(new Event("input", { bubbles: true })); // or React wouldn't hear of it
  }
  box.setSelectionRange(selectionStart, selectionEnd, selectionDirection ?? undefined);
}

function drawBoxes(layer: HTMLDivElement, box: HTMLInputElement, fields: SearchFields) {
  const found = fieldWords(box.value, fields);
  layer.hidden = !found.length;
  if (!found.length) return layer.replaceChildren();

  const text = document.createElement("span");
  let end = 0;
  for (const { at, word } of found) {
    const mark = document.createElement("mark");
    mark.textContent = box.value.slice(at, at + word.length + 1);
    text.append(box.value.slice(end, at), mark);
    end = at + word.length + 1;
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
