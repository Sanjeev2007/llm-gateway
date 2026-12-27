import type { Provider } from "../api";
import type { Timeframe } from "./TimeframePicker";

/**
 * An app's page, on the picks of the page that links to it. They're said also when they're the defaults, because the
 * app's page remembers its own: so "all providers" is said too, as a name that's none of them.
 */
export const appUsageLink = (appId: number, timeframe: Timeframe, provider?: Provider, model?: string) =>
  `/apps/${appId}?${new URLSearchParams({ ...timeframe, provider: provider ?? "all", ...(model && { model }) })}`;
