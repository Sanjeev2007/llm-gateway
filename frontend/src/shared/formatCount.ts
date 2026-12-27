// A whole number as the pages write it: 1,284.
export const formatCount = (count: number) => count.toLocaleString("en-US");

/** "1 request", "1,284 requests": the count with its word, in the plural unless it's one. */
export function counted(count: number, word: string) {
  return `${formatCount(count)} ${word}${count === 1 ? "" : "s"}`;
}

/** How many wait for approval, as the bell and the Live map's status line say it. */
export const peopleWaiting = (count: number) =>
  count === 1 ? "1 person is waiting" : `${formatCount(count)} people are waiting`;
