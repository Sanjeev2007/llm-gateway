import type { AppLimits } from "../api";
import { formatCount } from "./formatCount";

// An app's three limits, in the order they're shown.
export const LIMITS: readonly (readonly [keyof AppLimits, string])[] = [
  ["requests_per_minute", "Requests per minute"],
  ["tokens_per_minute", "Tokens per minute"],
  ["max_running", "Most running at once"],
];
// The gateway's own largest limit.
const MAX_LIMIT = 2_147_483_647;

// What's wrong with a box's number, or nothing.
export function limitProblem(typed: string) {
  const text = typed.trim();
  if (!/^[1-9]\d*$/.test(text)) return "must be a whole number, 1 or more";
  if (Number(text) > MAX_LIMIT) return `must be at most ${formatCount(MAX_LIMIT)}`;
}
