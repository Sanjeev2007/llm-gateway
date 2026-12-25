/** What a search's row says beside an app it found by a developer, and nothing for the others. */
export function foundBy(developers: string[]) {
  return developers.length ? `${developers.length > 1 ? "Developers" : "Developer"}: ${developers.join(", ")}` : "";
}
