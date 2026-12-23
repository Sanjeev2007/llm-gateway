import { useCallback, useEffect, useRef, useState } from "react";
import type { GatewayError } from "../api";

export type Loaded<Data> =
  | { state: "loading" }
  | { state: "failed"; error: GatewayError }
  | { state: "loaded"; data: Data };

/**
 * Loads a page's data. `load` must stay the same function between drawings (a function from api.ts,
 * or useCallback): a new one means other data, so it shows as loading again.
 * `reload` asks again, for after an action or "Try again", and keeps what's shown until the answer.
 */
export function useLoad<Data>(load: () => Promise<Data>) {
  const [answer, setAnswer] = useState<{ load: () => Promise<Data>; result: Loaded<Data> }>();
  const current = useRef(load);
  const newest = useRef(0);

  const reload = useCallback(async () => {
    const mine = ++newest.current;
    const load = current.current;
    const result: Loaded<Data> = await load().then(
      (data) => ({ state: "loaded", data }),
      (error: GatewayError) => ({ state: "failed", error })
    );
    if (mine === newest.current) {
      setAnswer({ load, result });
    }
  }, []);

  useEffect(() => {
    current.current = load;
    reload();
  }, [load, reload]);

  const shown: Loaded<Data> = answer?.load === load ? answer.result : { state: "loading" };
  return [shown, reload] as const;
}
