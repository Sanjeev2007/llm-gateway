/** The app's id that a parameter of an address says, or nothing when it can't be one: the gateway would refuse it. */
export function appIdOf(asked: string | null | undefined) {
  const id = Number(asked);
  return Number.isInteger(id) && id > 0 && id < 2 ** 31 ? id : undefined;
}
