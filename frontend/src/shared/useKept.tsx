import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useAddress } from "./useAddress";

// What the pages keep, by name. Only in memory, never in the browser's storage, and what's typed never in an
// address either: on the Apps page it may be a part of a key.
const Kept = createContext<Map<string, unknown> | null>(null);

/** Around the pages. When it leaves the screen, as at a logout, what they kept goes with it. */
export function Keeper({ children }: { children: ReactNode }) {
  const [kept] = useState(() => new Map<string, unknown>());
  return <Kept value={kept}>{children}</Kept>;
}

/** Like useState, but the value is still there when the page is opened again. */
export function useKept<Value>(name: string, first: Value) {
  const kept = useContext(Kept)!;
  const [value, setValue] = useState(() => (kept.has(name) ? (kept.get(name) as Value) : first));

  function keep(next: Value) {
    kept.set(name, next);
    setValue(next);
  }

  return [value, keep] as const;
}

/**
 * Like useKept, for a choice that's in the page's address too, so that a reload shows it. An address without it,
 * as from the menu, gets back what was picked last. Only what's picked is kept, not what a link brought.
 * `main` is the parameter that says whether the address has the choice.
 */
export function useKeptAddress(name: string, main: string) {
  const [address, changeAddress] = useAddress();
  const [kept, keep] = useKept<Record<string, string | undefined>>(name, {});
  const missing = !address.has(main) && kept[main] !== undefined;

  useEffect(() => {
    if (missing) {
      changeAddress(kept);
    }
  }, [missing]);

  // Read from what's kept while the address doesn't have it yet, so that the page never loads its default first.
  const read = (param: string) => (missing ? kept[param] : (address.get(param) ?? undefined));

  function pick(values: Record<string, string | undefined>) {
    keep(values);
    changeAddress(values);
  }

  return [read, pick] as const;
}
