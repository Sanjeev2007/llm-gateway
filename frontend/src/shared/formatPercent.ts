// Percentages, as the Live map and the usage pages write them.

// Cut, not rounded. The tiny addition keeps 29 of 100, which computes as 28.999…, from being cut to 28.
function cut(number: number) {
  return Math.floor(number + 1e-6);
}

/** "98.6%" from a share that goes from 0 to 1. Cut, so that one failure in thousands doesn't show as 100%. */
export function formatPercent(share: number) {
  return `${(cut(share * 1000) / 10).toFixed(1)}%`;
}

/** "29" from 29.4: a whole percentage, cut too. Under 1 it's "<1", so that a little doesn't show as none. */
export function formatWholePercent(percent: number) {
  const whole = cut(percent);
  return percent > 0 && !whole ? "<1" : String(whole);
}
