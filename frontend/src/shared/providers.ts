import type { FakeMode, Provider } from "../api";

// The providers' names as shown, in the order pages list them.
export const PROVIDER_LABELS: Record<Provider, string> = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  northwind: "Northwind AI",
};
export const PROVIDERS = Object.keys(PROVIDER_LABELS) as Provider[];

// The fake provider's modes in words.
export const MODE_WORDS: Record<FakeMode, string> = {
  normal: "Normal",
  slow: "Slow",
  never_starts: "Never starts",
  stops_halfway: "Stops halfway",
  error: "Error",
  too_many_requests: "Too many requests",
  out_of_money: "Out of money",
  written_wrong: "Written wrong",
};
