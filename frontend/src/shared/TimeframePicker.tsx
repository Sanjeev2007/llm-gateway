// The timeframe of a page: a list of choices, and for "Custom" a From and a To. The choice is in the page's
// address (?timeframe=…&from=…&to=…), so a reload keeps it, and each page remembers it until the login ends.
import { DatePicker, DatePickerContent, DatePickerInput, DatePickerTrigger } from "@ui-sdk/react/date-picker";
import { Field, FieldError } from "@ui-sdk/react/field";
import { useEffect, useMemo, useState } from "react";
import { PickList } from "./PickList";
import { useKeptAddress } from "./useKept";
import "./TimeframePicker.css";

const CHOICES = [
  { value: "hour", label: "Last hour" },
  { value: "day", label: "1 day" },
  { value: "3-days", label: "3 days" },
  { value: "week", label: "1 week" },
  { value: "month", label: "1 month" },
  { value: "custom", label: "Custom" },
] as const;

type Choice = (typeof CHOICES)[number]["value"];

/** What a page sends to the gateway. `from` and `to`, dates like 2026-12-23, are only there for "custom". */
export interface Timeframe {
  timeframe: Choice;
  from?: string;
  to?: string;
}

interface Days {
  from?: string;
  to?: string;
}

// The browser's date, like 2026-12-23, which is how "en-CA" writes it.
const today = () => new Date().toLocaleDateString("en-CA");

/** Whether it goes on up to now: all but a custom one whose last day is gone. */
export const isRunning = ({ to }: Timeframe) => !to || to >= today();

/** Whether it has more than one day, so that a time of day alone doesn't say which. */
export const isLongerThanADay = ({ timeframe, from, to }: Timeframe) =>
  timeframe === "custom" ? from !== to : timeframe !== "hour" && timeframe !== "day";

// A real date, within the days the gateway takes: 2000 and later.
function isDay(text: string | undefined): text is string {
  if (!text || !/^\d{4}-\d{2}-\d{2}$/.test(text) || text < "2000-01-01" || text > "9999-12-30") {
    return false;
  }
  const date = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(text);
}

// Why two dates can't be a timeframe, although each is one.
function whyNot(from: string, to: string): string | undefined {
  if (to < from) {
    return "To can't be before From";
  }
  if (from > today()) {
    return "From can't be after today";
  }
}

/** The timeframe that these parameters of an address say, or `fallback` when they say none, or a wrong one. */
export function timeframeOf(
  asked: string | null | undefined,
  from: string | null | undefined,
  to: string | null | undefined,
  fallback: Exclude<Choice, "custom">
): Timeframe {
  if (asked === "custom") {
    const days = { from: from ?? undefined, to: to ?? undefined };
    return isDay(days.from) && isDay(days.to) && !whyNot(days.from, days.to)
      ? { timeframe: asked, ...days }
      : { timeframe: fallback };
  }
  return { timeframe: CHOICES.find(({ value }) => value === asked)?.value ?? fallback };
}

/**
 * The page's timeframe, and how to pick another: the one in its address, or else the one picked on it last, or else
 * `fallback`. `page` names who remembers it.
 */
export function useTimeframe(
  page: string,
  fallback: Exclude<Choice, "custom">
): [Timeframe, (next: Timeframe) => void] {
  const [read, keep] = useKeptAddress(`${page} timeframe`, "timeframe", "from", "to");
  const asked = read("timeframe");
  const from = read("from");
  const to = read("to");

  const timeframe = useMemo(() => timeframeOf(asked, from, to, fallback), [asked, from, to, fallback]);

  function pick({ timeframe, from, to }: Timeframe) {
    keep({ timeframe, from, to }); // the page's other parameters stay
  }

  return [timeframe, pick];
}

export function TimeframePicker({ value, onPick }: { value: Timeframe; onPick: (next: Timeframe) => void }) {
  // A custom timeframe that isn't complete or right yet. The page keeps the last one meanwhile.
  // It's forgotten as soon as the timeframe in the address is another one.
  const [draft, setDraft] = useState<Days & { over: Timeframe }>();
  const typing = draft?.over === value ? draft : undefined;
  const choice = typing ? "custom" : value.timeframe;
  const days: Days = typing ?? value;
  // Which boxes hold text that's no date. Nothing is applied while one does.
  const [bad, setBad] = useState<Partial<Record<keyof Days, boolean>>>({});
  const problem = !bad.from && !bad.to && days.from && days.to ? whyNot(days.from, days.to) : undefined;

  function pickChoice(picked: Choice) {
    if (picked === "custom") {
      setDraft({ over: value, from: value.from, to: value.to });
    } else {
      setDraft(undefined);
      onPick({ timeframe: picked });
    }
  }

  function apply({ from, to }: Days) {
    if (isDay(from) && isDay(to) && !whyNot(from, to)) {
      onPick({ timeframe: "custom", from, to });
    }
  }

  const other = (end: keyof Days) => (end === "from" ? "to" : "from");

  function pickDay(end: keyof Days, day: string | undefined) {
    const next = { from: days.from, to: days.to, [end]: day };
    setDraft({ over: value, ...next });
    if (!bad[other(end)]) {
      apply(next);
    }
  }

  function markBox(end: keyof Days, invalid: boolean) {
    if (invalid === !!bad[end]) {
      return;
    }
    setBad({ ...bad, [end]: invalid });
    // The date it held before, typed again, changes no value, so what waited for this box is applied here.
    if (!invalid && typing && !bad[other(end)]) {
      apply(typing);
    }
  }

  return (
    <div className="timeframe">
      <PickList label="Timeframe" items={[...CHOICES]} value={choice} onPick={pickChoice} />
      {choice === "custom" && (
        <>
          <Day
            label="From date"
            value={days.from}
            invalid={bad.from}
            onPick={(day) => pickDay("from", day)}
            onInvalid={(invalid) => markBox("from", invalid)}
          />
          <span className="faint">to</span>
          <Day
            label="To date"
            value={days.to}
            invalid={bad.to}
            onPick={(day) => pickDay("to", day)}
            onInvalid={(invalid) => markBox("to", invalid)}
          />
          {problem && <span role="alert">{problem}</span>}
        </>
      )}
    </div>
  );
}

function Day({
  label,
  value,
  invalid,
  onPick,
  onInvalid,
}: {
  label: string;
  value: string | undefined;
  invalid: boolean | undefined;
  onPick: (day: string | undefined) => void;
  onInvalid: (invalid: boolean) => void;
}) {
  return (
    // The field links the message to the box, for screen readers.
    <Field invalid={invalid}>
      <DatePicker
        locale="en-GB"
        value={value ?? null}
        onValueChange={(day) => onPick((day as string | null) || undefined)}
      >
        {(state) => (
          <>
            <div data-slot="row">
              <DatePickerInput aria-label={label} placeholder="dd/mm/yyyy" />
              <DatePickerTrigger data-variant="ghost">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                  <path d="M8 2v4M16 2v4M3 10h18" />
                  <rect width="18" height="18" x="3" y="4" rx="2" />
                </svg>
              </DatePickerTrigger>
            </div>
            <DatePickerContent />
            <Watch invalid={state.invalid} onChange={onInvalid} />
          </>
        )}
      </DatePicker>
      {/* ui-sdk only turns the box red. */}
      {invalid && (
        <FieldError match role="alert">
          Enter a date as dd/mm/yyyy
        </FieldError>
      )}
    </Field>
  );
}

// Only the date picker knows that its text is no date, and it says so to what it draws.
function Watch({ invalid, onChange }: { invalid: boolean; onChange: (invalid: boolean) => void }) {
  useEffect(() => onChange(invalid), [invalid]);
  return null;
}
