import { useTypingPause } from "./useTypingPause";

/**
 * A box's message, once typing in it has stopped for a second: not at every letter. `problem` is what's wrong
 * with `typed` now. Give none for a box nobody has typed in.
 */
export function useLateProblem(typed: string, problem: string | undefined) {
  // The message is watched too: another box can bring one here, and it waits the same way.
  return useTypingPause(`${typed}\n${problem}`, 1000) ? problem : undefined;
}
