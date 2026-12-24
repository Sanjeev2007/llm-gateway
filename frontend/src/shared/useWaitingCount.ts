import { useEffect, useState } from "react";
import { useLocation } from "react-router";
import { getWaitingCount } from "../api";

const ASK_EVERY_MS = 30_000;

/**
 * How many people are waiting for approval, for the menu. Only asked for an admin; 0 for anyone else.
 * Asked again every 30 seconds, when a background tab is shown again, and on every page change, which includes
 * the one the Person page makes after an approval, a rejection or an unblock. A failed ask leaves the number as it
 * was and says nothing. A login that has ended goes to Login, as after any call (api.ts).
 */
export function useWaitingCount(admin: boolean) {
  const { key } = useLocation();
  const [waiting, setWaiting] = useState(0);

  useEffect(() => {
    if (!admin) {
      return;
    }
    let replaced = false; // an answer from before the page changed may be from before an approval
    async function ask() {
      try {
        const answer = await getWaitingCount();
        if (!replaced) {
          setWaiting(answer.waiting);
        }
      } catch {
        // The next ask tries again.
      }
    }
    // A browser may slow the timer down in a background tab, so it also asks when the tab is shown.
    const askIfShown = () => {
      if (!document.hidden) {
        ask();
      }
    };
    ask();
    const timer = setInterval(ask, ASK_EVERY_MS);
    document.addEventListener("visibilitychange", askIfShown);
    return () => {
      replaced = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", askIfShown);
    };
  }, [admin, key]);

  return admin ? waiting : 0;
}
