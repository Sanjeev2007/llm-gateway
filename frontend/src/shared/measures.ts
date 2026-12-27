import type { Measure, Provider } from "../api";
import { PROVIDER_LABELS } from "./providers";

interface MeasureWords {
  label: string; // where it's picked
  heading: string; // the map's
  followsTimeframe: boolean;
  thicker: string; // what a thicker band has
  bands: string; // what all the bands are, for screen readers
  all: string; // what an app's share is a part of
  none: (provider?: string) => string; // for a map without any, of this provider or of all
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
    none: (provider) => `No budgets${provider ? ` for ${provider}` : ""} yet.`,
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
    none: (provider) => `Nothing spent${provider ? ` at ${provider}` : ""} in this timeframe.`,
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
    none: (provider) => `No requests${provider ? ` to ${provider}` : ""} in this timeframe.`,
    others: "other busy app",
    which: "",
  },
};

/** What a map of one provider, or of one model of it, is said to be of. A budget is the provider's: a model has none. */
export const mapOf = (measure: Measure, provider?: Provider, model?: string) =>
  (measure !== "budget" && model) || (provider && PROVIDER_LABELS[provider]);

/** The measure that an address names, or the first one when it names none, or a wrong one. */
export const measureOf = (asked: string | null | undefined): Measure =>
  (Object.keys(MEASURES) as Measure[]).find((measure) => measure === asked) ?? "budget";
