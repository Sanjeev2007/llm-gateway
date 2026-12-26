// Keeps the open Live map up to date. Every 3 seconds it asks what's new: the requests that ended, which are drawn as
// dots, and what's blocked or down now. The numbers and bands follow, but less often: reading them is slow, and they'd
// jump about.
import { useEffect, useRef, useState } from "react";
import {
  getMapNews,
  getNewsStart,
  type LiveMap,
  type MapNews,
  type MapView,
  type NewRequest,
  type NewsStart,
} from "../../api";
import { isRunning } from "../../shared/TimeframePicker";
import type { useList } from "../../shared/useList";

const ASK_EVERY_MS = 3_000;
const READ_EVERY_MS = 15_000; // the numbers and bands
// After a longer silence, as when the computer slept or the gateway was away, the map goes on from now: what ended
// meanwhile isn't played back.
const LONGEST_SILENCE_MS = 10_000;
const MOST_DOTS = 5;
const APART_MS = 120; // dots that start together, or those of one app would look like one
const ARRIVED_AFTER_MS = 2_700; // by then the dots of an answer have arrived

export type Dot = NewRequest & { wait: number };

/** The map with the news' blocked apps and states, or the same one if it says so already. */
function withNews<Shown extends LiveMap>(map: Shown, { blocked, providers }: MapNews): Shown {
  const reasons = new Map(blocked.map(({ app_id, reason }) => [app_id, reason]));
  const apps = map.apps.map((app) => ({ ...app, blocked: reasons.get(app.id) ?? null }));
  const more_blocked = blocked.length - apps.filter((app) => app.blocked).length;
  const isKnown =
    more_blocked === map.more_blocked &&
    apps.every((app, i) => app.blocked === map.apps[i].blocked) &&
    map.providers.every(({ name, state }) => state === providers[name]);
  if (isKnown) return map;
  return {
    ...map,
    apps,
    more_blocked,
    providers: map.providers.map((provider) => {
      const state = providers[provider.name];
      // Since when comes with the numbers.
      return state === provider.state ? provider : { ...provider, state, is_down: state === "down", since: null };
    }),
  };
}

/**
 * `load` reads the map of `view`, and `list` is what useList made of it. Gives the requests to draw as dots, and what
 * takes one away when it has arrived.
 */
export function useNews<Shown extends LiveMap>(
  list: ReturnType<typeof useList<Shown>>,
  load: () => Promise<Shown>,
  { timeframe, provider, model }: Pick<MapView, "timeframe" | "provider" | "model">
) {
  const [dots, setDots] = useState<Dot[]>([]);
  const newest = useRef(list);
  newest.current = list;

  useEffect(() => {
    let from: { answer?: NewsStart } = {}; // what the next question goes on from. Without an answer: from now
    let askedAt = 0; // when that answer was asked for
    let readAt = Date.now(); // useList is reading the map now
    let isOld = false; // whether something came that the map's numbers don't have
    let left = false;

    // What ends until the next answer is missed, so the numbers are read again.
    function startAnew() {
      from = {};
      isOld = true;
    }

    function readIfOld() {
      if (left || !isOld || Date.now() - readAt < READ_EVERY_MS) return;
      isOld = false;
      readAt = Date.now();
      // Like "Load more", so that the answer is dropped when another map was asked for meanwhile.
      newest.current.loadMore(
        () => load().catch(() => void (isOld = true)),
        (shown, next) => next ?? shown
      );
    }

    function show(news: MapNews) {
      const { list, loadMore } = newest.current;
      if (list.state !== "loaded") return; // nothing to draw on
      if (withNews(list.data, news) !== list.data) {
        isOld = true; // another app may join the map
        loadMore(async () => news, withNews);
      }
      if (news.requests.length) {
        isOld = true;
        const next = news.requests.map((request, i) => ({ ...request, wait: i * APART_MS }));
        setDots((dots) => [...dots, ...next].slice(-MOST_DOTS));
      }
    }

    async function ask() {
      if (document.hidden || !isRunning(timeframe)) return;
      if (from.answer && Date.now() - askedAt > LONGEST_SILENCE_MS) startAnew();
      const mine = from;
      const now = Date.now();
      const news = await (mine.answer ? getMapNews(mine.answer, provider, model) : getNewsStart()).catch(() => undefined);
      // Only the first answer to a question counts: a later one to the same would bring the same requests again.
      if (!news || left || mine !== from) return;
      from = { answer: news };
      askedAt = now;
      if ("requests" in news) show(news as MapNews);
      setTimeout(readIfOld, ARRIVED_AFTER_MS); // the bands change behind the dots, not under them
    }

    function onVisibility() {
      startAnew();
      ask();
    }

    ask();
    const asking = setInterval(ask, ASK_EVERY_MS);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      left = true;
      clearInterval(asking);
      document.removeEventListener("visibilitychange", onVisibility);
      setDots([]);
    };
  }, [load]);

  const arrived = (code: string) => setDots((dots) => dots.filter((dot) => dot.code !== code));
  return { dots, arrived };
}
