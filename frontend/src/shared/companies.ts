import type { Company } from "../api";

// The companies' names as shown, in the order pages list them.
export const COMPANY_LABELS: Record<Company, string> = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  northwind: "Northwind AI",
};
export const COMPANIES = Object.keys(COMPANY_LABELS) as Company[];
