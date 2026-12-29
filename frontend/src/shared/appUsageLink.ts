import type { Provider } from "../api";
import type { Timeframe } from "./TimeframePicker";

/**
 * The picks of the page that links to one with usage. They're said also when they're the defaults, because the page
 * that opens remembers its own: so "all providers" is said too, as a name that's none of them.
 */
const picks = (timeframe: Timeframe, provider?: Provider, model?: string) =>
  new URLSearchParams({ ...timeframe, provider: provider ?? "all", ...(model && { model }) });

/** An app's page, on the picks of the page that links to it. */
export const appUsageLink = (appId: number, timeframe: Timeframe, provider?: Provider, model?: string) =>
  `/apps/${appId}?${picks(timeframe, provider, model)}`;

/** The Usage page, on the picks of the page that links to it. */
export const usageLink = (timeframe: Timeframe, provider?: Provider, model?: string) =>
  `/usage?${picks(timeframe, provider, model)}`;
