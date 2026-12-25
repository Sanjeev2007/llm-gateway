import { useRef } from "react";
import { popUpRefusal } from "./PopUp";
import { useAnswer, type Loaded } from "./useLoad";

/**
 * Loads a list that comes a page at a time, and is searched or filtered. Like useLoad, but another `load`
 * (a new search or filter) keeps what's shown until its answer comes, so only the first opening is "loading".
 *
 * `list` is the first page with what `loadMore` has added. `asking` is true while it still answers an older
 * search than the one asked last. After a failed search the next one is "loading", not the old failure.
 * `firstPage` is for <LoadMore>: another number for each first page, and null while `asking`.
 * `reload` asks for the first page again.
 */
export function useList<Data>(load: () => Promise<Data>) {
  const { answer, setAnswer, reload, asked, onScreen } = useAnswer(load);
  const newest = useRef(answer);
  newest.current = answer;

  /** `ask` gets the rows after those shown, and `add` puts them behind them. */
  async function loadMore<Next>(ask: (shown: Data) => Promise<Next>, add: (shown: Data, next: Next) => Data) {
    // Not while a newer search is asked: what's shown isn't what would be asked for.
    if (answer?.result.state !== "loaded" || answer.load !== load) {
      return;
    }
    const { number, result } = answer;
    // False once the page was left, something else was searched, or the list got another first page.
    const wanted = () => onScreen.current && asked.current === load && newest.current?.number === number;
    try {
      const next = await ask(result.data);
      if (wanted()) {
        // Added to what's there now: another list on the page may have grown meanwhile.
        setAnswer((now) =>
          now?.number === number && now.result.state === "loaded"
            ? { ...now, result: { state: "loaded", data: add(now.result.data, next) } }
            : now
        );
      }
    } catch (refusal) {
      if (wanted()) {
        popUpRefusal(refusal);
      }
    }
  }

  const asking = answer !== undefined && answer.load !== load;
  const list: Loaded<Data> =
    !answer || (asking && answer.result.state === "failed") ? { state: "loading" } : answer.result;
  return { list, asking, firstPage: asking ? null : (answer?.number ?? 0), reload, loadMore };
}
