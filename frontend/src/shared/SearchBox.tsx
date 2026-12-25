import { Input } from "@ui-sdk/react/input";
import { useEffect, useRef, useState } from "react";
import Icon from "../Icon";
import { FieldWords } from "./FieldWords";
import { withFieldWords, type SearchFields } from "./searchFields";
import { useTypingPause } from "./useTypingPause";
import "./SearchBox.css";

export const SEARCH_PAUSE_MS = 500; // after typing stops
export const SEARCH_MAX_LENGTH = 254; // the longest search the gateway takes

interface SearchBoxProps {
  label: string;
  placeholder: string;
  start?: string; // what was searched before the page was left: the box starts with it, and doesn't search it again
  /** What to search for, without spaces around it. Empty: no search. */
  onSearch: (words: string) => void;
  onType?: (typed: string) => void; // every change, at once
  onEnter?: (typed: string) => void; // Enter, also for a text that was searched already
  fields?: SearchFields; // what can be typed as name:value, if the list knows fields
}

/**
 * A list's search box. It searches half a second after typing stops, and at once when it's emptied or on Enter,
 * never for the same text twice in a row. It keeps what's typed, so it has to stay on the page while the list
 * changes. The text may be part of a key: the browser doesn't keep or spell-check it, and it stays out of the
 * page's address.
 */
export function SearchBox({ label, placeholder, start = "", onSearch, onType, onEnter, fields }: SearchBoxProps) {
  // A kept search is shown with its field words written right too.
  const [first] = useState(() => (fields ? withFieldWords(start, fields) : start));
  const [typed, setTyped] = useState(first);
  const input = useRef<HTMLInputElement>(null);
  const paused = useTypingPause(typed, SEARCH_PAUSE_MS);
  const searched = useRef(first);

  function search(text: string) {
    const words = text.trim();
    if (words !== searched.current) {
      searched.current = words;
      onSearch(words);
    }
  }

  useEffect(() => {
    if (paused) {
      search(typed);
    }
  }, [paused]);

  return (
    <form
      className="search"
      onSubmit={(event) => {
        event.preventDefault();
        search(typed);
        onEnter?.(typed);
      }}
    >
      <Icon>
        <circle cx="11" cy="11" r="8" />
        <path d="m21 21-4.3-4.3" />
      </Icon>
      <Input
        ref={input}
        aria-label={label}
        placeholder={placeholder}
        value={typed}
        maxLength={SEARCH_MAX_LENGTH}
        autoComplete="off"
        spellCheck={false}
        onChange={(event) => {
          const text = event.currentTarget.value;
          setTyped(text);
          onType?.(text);
          if (!text.trim()) {
            search(text);
          }
        }}
      />
      {fields && <FieldWords input={input} fields={fields} />}
    </form>
  );
}
