import { useSearchParams } from "react-router";

/** The parameters in the page's address, and how to change some of them: the others stay, and `undefined` takes
    one out. */
export function useAddress() {
  const [address, setAddress] = useSearchParams();

  function change(values: Record<string, string | undefined>) {
    const changed = new URLSearchParams(address);
    for (const [name, value] of Object.entries(values)) {
      if (value) {
        changed.set(name, value);
      } else {
        changed.delete(name);
      }
    }
    // Replaced, so that Back leaves the page instead of stepping through the changes.
    setAddress(changed, { replace: true });
  }

  return [address, change] as const;
}
