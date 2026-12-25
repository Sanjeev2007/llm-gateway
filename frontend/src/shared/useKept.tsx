import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useLocation } from "react-router";
import { useAddress } from "./useAddress";

// What the pages keep, by name. Only in memory, never in the browser's storage, and what's typed never in an
// address either: on the Apps page it may be a part of a key.
const Kept = createContext<{ kept: Map<string, unknown>; loadedAt: string } | null>(null);

/** Around the pages. When it leaves the screen, as at a logout, what they kept goes with it.
    `loadedAt` is the place in the browser's history that the dashboard was loaded at. */
export function Keeper({ loadedAt, children }: { loadedAt: string; children: ReactNode }) {
  const [kept] = useState(() => new Map<string, unknown>());
  return <Kept value={{ kept, loadedAt }}>{children}</Kept>;
}

/** Like useState, but the value is still there when the page is opened again. */
export function useKept<Value>(name: string, first: Value) {
  const { kept } = useContext(Kept)!;
  const [value, setValue] = useState(() => {
    if (!kept.has(name)) {
      kept.set(name, first);
    }
    return kept.get(name) as Value;
  });

  function keep(next: Value) {
    kept.set(name, next);
    setValue(next);
  }

  return [value, keep] as const;
}

/**
 * Like useKept, for a choice that's in the page's address too, so that a reload shows it. An address without it,
 * as from the menu, gets back what was picked last. What a link in the dashboard brought isn't kept, but what the
 * dashboard was loaded with is: after a reload that's what was picked.
 * `main` is the parameter that says whether the address has the choice, and `more` are the others that belong to it.
 */
export function useKeptAddress(name: string, main: string, ...more: string[]) {
  const [address, changeAddress] = useAddress();
  const { loadedAt } = useContext(Kept)!;
  const loaded = useLocation().key === loadedAt;
  const [kept, keep] = useKept<Record<string, string | undefined>>(
    name,
    loaded ? Object.fromEntries([main, ...more].map((param) => [param, address.get(param) ?? undefined])) : {}
  );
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
