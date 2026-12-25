import type { Measure } from "../api";

interface MeasureWords {
  label: string; // where it's picked
  heading: string; // the map's
  followsTimeframe: boolean;
  thicker: string; // what a thicker band has
  bands: string; // what all the bands are, for screen readers
  all: string; // what an app's share is a part of
  none: string; // for a map without any
  // The apps beyond the map's own: "3 other apps", and with `which` on the Apps page, where nothing else says it.
  others: string;
  which: string;
}

/** What the thickness of the Live map's bands can stand for, in words, in the order they're picked from. */
export const MEASURES: Record<Measure, MeasureWords> = {
  budget: {
    label: "Budget",
    heading: "Monthly budgets",
    followsTimeframe: false,
    thicker: "bigger budget",
    bands: "Budgets",
    all: "all budgets",
    none: "No budgets yet.",
    others: "other app",
    which: " with a budget",
  },
  spent: {
    label: "Spent",
    heading: "Spent",
    followsTimeframe: true,
    thicker: "more spent",
    bands: "Spending",
    all: "all spending",
    none: "Nothing spent in this timeframe.",
    others: "other app",
    which: " with spending",
  },
  requests: {
    label: "Requests",
    heading: "Traffic",
    followsTimeframe: true,
    thicker: "more requests",
    bands: "Requests",
    all: "all requests",
    none: "No requests in this timeframe.",
    others: "other busy app",
    which: "",
  },
};

/** The measure that an address names, or the first one when it names none, or a wrong one. */
export const measureOf = (asked: string | null | undefined): Measure =>
  (Object.keys(MEASURES) as Measure[]).find((measure) => measure === asked) ?? "budget";
