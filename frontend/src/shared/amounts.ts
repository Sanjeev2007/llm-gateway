// An amount of dollars as a box takes it, by the gateway's rule.
export const AMOUNT_RULE = "must be dollars from 0 to 1,000,000, with at most 2 decimals, like 50.00";

export const isAmount = (text: string) => /^\d{1,7}(\.\d{1,2})?$/.test(text) && Number(text) <= 1_000_000;
