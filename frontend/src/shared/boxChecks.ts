// What a page can check in a box by itself, in the gateway's words. The gateway checks all of it again, so
// change both together. Each gives what's wrong, or nothing.

// The gateway's own longest text.
const MAX_LENGTH = 254;
// Counted as the gateway counts: an emoji is one character, not two.
const countOf = (text: string) => [...text].length;
const EMAIL_SHAPE = /^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$/;

/** A name, or an email before its shape is looked at. `what` is what's asked for, as in "username needed". */
export function textProblem(typed: string, what = "name") {
  const text = typed.trim();
  if (!text) return `${what} needed`;
  if (countOf(text) > MAX_LENGTH) return `must be at most ${MAX_LENGTH} characters`;
}

export function appNameProblem(typed: string) {
  if (typed.trim() && !/[\p{L}\p{N}]/u.test(typed)) return "an app name needs at least one letter or number";
  return textProblem(typed);
}

export function emailProblem(typed: string) {
  const problem = textProblem(typed, "email");
  if (problem) return problem;
  if (!EMAIL_SHAPE.test(typed.trim())) return "must look like name@company.com";
}

// An amount of dollars.
export function amountProblem(typed: string) {
  if (!typed) return "amount needed";
  if (!/^\d{1,7}(\.\d{1,2})?$/.test(typed) || Number(typed) > 1_000_000) {
    return "must be dollars from 0 to 1,000,000, with at most 2 decimals, like 50.00";
  }
}

// Spaces are part of a password.
export function newPasswordProblem(password: string) {
  if (!password) return "password needed";
  if (countOf(password) < 8) return "must be at least 8 characters";
}
