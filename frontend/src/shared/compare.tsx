// How a tile says the change from the period before: on the Live map and on Usage.

// The colour of a change and of the small line: for the better, for the worse, or "" for no change to speak of.
export type Tone = "good" | "bad" | "";

/**
 * The line under a tile's number: how much more there is than in the period before, rounded as it's shown.
 * `moreIsGood` says which way is for the better. Nothing when there's no period before to compare with.
 */
export function compare(by: number | null, moreIsGood: boolean, size: (by: number) => string, before: string) {
  if (by === null) return {};
  const tone: Tone = by === 0 ? "" : by > 0 === moreIsGood ? "good" : "bad";
  const under = (
    <>
      <span className={tone}>
        {by !== 0 && (
          // The arrow says which way, so that the colour isn't the only sign.
          <span role="img" aria-label={by > 0 ? "up" : "down"}>
            {by > 0 ? "▲ " : "▼ "}
          </span>
        )}
        {size(Math.abs(by))}
      </span>{" "}
      {before}
    </>
  );
  return { tone, under };
}
