import { useCallback, useEffect, useRef, useState } from "react";
import type { GatewayError } from "../api";
import { popUp } from "./PopUp";
import { useOnScreen } from "./useOnScreen";

export type Loaded<Data> =
  | { state: "loading" }
  | { state: "failed"; error: GatewayError }
  | { state: "loaded"; data: Data };

/**
 * Loads a page's data. `load` must stay the same function between drawings (a function from api.ts,
 * or useCallback): a new one means other data, so it shows as loading again.
 * `reload` asks again, for after an action or "Try again", and keeps what's shown until the answer. If data is
 * shown and it can't be loaded again, it stays, with what was typed on it, and a pop-up says so. `done` is what
 * an action has just said: that pop-up then says both. Once the page was left, nothing is said.
 */
export function useLoad<Data>(load: () => Promise<Data>) {
  const { answer, reload } = useAnswer(load);
  const shown: Loaded<Data> = answer?.load === load ? answer.result : { state: "loading" };
  return [shown, reload] as const;
}

/**
 * The asking behind useLoad and useList: the newest answer, with the `load` it came from and the number of
 * that call. `asked` is the `load` asked last, so a newer one than `answer.load` while its answer is awaited.
 */
export function useAnswer<Data>(load: () => Promise<Data>) {
  const [answer, setAnswer] = useState<{ load: () => Promise<Data>; result: Loaded<Data>; number: number }>();
  const current = useRef(load);
  const newest = useRef(0);
  const shownData = useRef<() => Promise<Data>>(undefined); // the `load` whose data is on screen, if any
  const onScreen = useOnScreen();

  const reload = useCallback(async (done?: string) => {
    const mine = ++newest.current;
    const load = current.current;
    const result: Loaded<Data> = await load().then(
      (data) => ({ state: "loaded", data }),
      (error: GatewayError) => ({ state: "failed", error })
    );
    if (mine !== newest.current || !onScreen.current) {
      return;
    }
    // These aren't failures to load: the gateway answered that what's shown is gone, or no longer for this person.
    const gone = result.state === "failed" && ["not_found", "not_allowed"].includes(result.error.type);
    if (result.state === "failed" && !gone && shownData.current === load) {
      popUp(
        done
          ? `${done.replace(/\.$/, "")}. The page couldn't be loaded again, so it may be out of date.`
          : "Couldn't load the page again. What you see may be out of date."
      );
      return;
    }
    shownData.current = result.state === "loaded" ? load : undefined;
    setAnswer({ load, result, number: mine });
  }, []);

  useEffect(() => {
    current.current = load;
    reload();
  }, [load, reload]);

  return { answer, setAnswer, reload, asked: current, onScreen };
}
