/**
 * Asks now, every `everyMs` while the tab is shown, and as soon as it's shown again. An answer to an older question
 * than one already heard is dropped. `onHeard` gets undefined when a question failed.
 */
export function askWhileShown<Answer>(
  question: () => Promise<Answer>,
  everyMs: number,
  onHeard: (answer: Answer | undefined) => void
) {
  let asked = 0;
  let heard = 0; // the newest question that has been answered
  let stopped = false;

  async function ask() {
    const mine = ++asked;
    const answer = await question().catch(() => undefined);
    if (stopped || mine < heard) return;
    heard = mine;
    onHeard(answer);
  }

  const askIfShown = () => {
    if (!document.hidden) ask();
  };
  askIfShown();
  const timer = setInterval(askIfShown, everyMs);
  document.addEventListener("visibilitychange", askIfShown);

  return {
    ask, // at once, also while the tab is hidden
    stop() {
      stopped = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", askIfShown);
    },
  };
}
