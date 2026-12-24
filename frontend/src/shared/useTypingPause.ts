import { useEffect, useMemo, useState } from "react";

/** Whether `typed` has stayed the same for `ms`, so typing has stopped. True for what was there from the start. */
export function useTypingPause(typed: string, ms: number) {
  // A new one for every change, so that typing something and taking it back counts as typing too.
  const change = useMemo(() => ({}), [typed]);
  const [paused, setPaused] = useState(change);

  useEffect(() => {
    const timer = setTimeout(() => setPaused(change), ms);
    return () => clearTimeout(timer);
  }, [change, ms]);

  return paused === change;
}
