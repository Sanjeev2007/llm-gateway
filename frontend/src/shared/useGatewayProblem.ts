import { useEffect, useMemo, useState } from "react";

/**
 * A box's message that only the gateway knows, like a name that's taken. It's asked about once typing has
 * stopped for a second. Give nothing as `typed` when there's nothing to ask: the page's own check already
 * complains, or it's what's saved. If asking fails it stays quiet, because Save checks it again.
 */
export function useGatewayProblem(
  typed: string | undefined,
  ask?: (typed: string) => Promise<{ problem: string | null }>
) {
  // A new one for every change, so that an answer about an earlier text doesn't show, also after typing it back.
  const change = useMemo(() => ({}), [typed]);
  const [answer, setAnswer] = useState<{ change: object; problem: string | null }>();

  useEffect(() => {
    if (typed === undefined || !ask) return;
    let late = false;
    const timer = setTimeout(async () => {
      try {
        const { problem } = await ask(typed);
        if (!late) setAnswer({ change, problem });
      } catch {
        // Quiet: see above.
      }
    }, 1000);
    return () => {
      late = true;
      clearTimeout(timer);
    };
  }, [change]);

  return (answer?.change === change && answer.problem) || undefined;
}
