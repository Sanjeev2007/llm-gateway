import { createContext, useContext, useState, type ReactNode } from "react";

// What the pages keep, by name. Only in memory, never in an address or the browser's storage:
// what's typed on the Apps page may be a part of a key.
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
