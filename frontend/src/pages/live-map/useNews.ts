// Keeps the open Live map up to date. It asks what's new again and again: the requests that ended, which are drawn as
// dots, and what's blocked or down now. The numbers and bands follow, but less often: reading them is slow, and they'd
// jump about.
import { useEffect, useRef, useState } from "react";
import {
  getMapNews,
  type LiveMap,
  type MapNews,
  type MapView,
  type NewRequest,
} from "../../api";
import { isRunning } from "../../shared/TimeframePicker";
import type { useList } from "../../shared/useList";

const ASK_AFTER_MS = 3_000; // the answer before. By then all its dots have arrived
const LONGEST_ANSWER_MS = 10_000;
const READ_EVERY_MS = 15_000; // the numbers and bands
// After a longer silence, as when the computer slept or the gateway was away, the map goes on from now: what ended
// meanwhile isn't played back.
const LONGEST_SILENCE_MS = 10_000;
const MOST_DOTS = 5;
const APART_MS = 120; // dots that start together, or those of one app would look like one

export type Dot = NewRequest & { wait: number };

/** As many as may be drawn, the newest, and always the one under the mouse. */
function newestOf(dots: Dot[], held: string | null) {
  let tooMany = dots.length - MOST_DOTS;
  return dots.filter(({ code }) => code === held || tooMany-- <= 0);
}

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
 * `load` reads the map of `view`, and `list` is what useList made of it. Gives the requests to draw as dots, what
 * takes one away when it has arrived, and what keeps the one under the mouse.
 */
export function useNews<Shown extends LiveMap>(
  list: ReturnType<typeof useList<Shown>>,
  load: (byItself?: boolean) => Promise<Shown>,
  { timeframe, provider, model }: Pick<MapView, "timeframe" | "provider" | "model">
) {
  const [dots, setDots] = useState<Dot[]>([]);
  const newest = useRef(list);
  newest.current = list;
  const held = useRef<string | null>(null); // the dot under the mouse

  useEffect(() => {
    let since: MapNews | undefined; // the last answer. Without one the map goes on from now
    let answeredAt = 0;
    let readAt = Date.now(); // useList is reading the map now
    let changes = 0; // what came that the map's numbers may not have
    let read = 0; // how many of these they have
    let asking: AbortController | undefined; // the one question that's on its way
    let next: ReturnType<typeof setTimeout>;

    // What ends until the next answer is missed, so the numbers are read again.
    function startAnew() {
      since = undefined;
      changes++;
    }

    function readIfOld() {
      if (read === changes || Date.now() - readAt < READ_EVERY_MS) return;
      const having = changes;
      readAt = Date.now();
      // Like "Load more", so that the answer is dropped when another map was asked for meanwhile.
      newest.current.loadMore(
        () => load(true).catch(() => undefined),
        (shown, map) => {
          if (map) read = having;
          return map ?? shown;
        }
      );
    }

    function show(news: MapNews) {
      const { list, loadMore } = newest.current;
      if (news.requests.length) changes++;
      if (list.state !== "loaded") return; // nothing to draw on
      if (withNews(list.data, news) !== list.data) {
        changes++; // another app may join the map
        loadMore(async () => news, withNews);
      }
      const drawn = news.requests.filter((request) => !request.no_dot);
      if (drawn.length) {
        const started = drawn.map((request, i) => ({ ...request, wait: i * APART_MS }));
        setDots((dots) => newestOf([...dots, ...started], held.current));
      }
    }

    // One question at a time, and the next one a while after its answer. So no request is told twice.
    async function ask() {
      if (!isRunning(timeframe)) return;
      if (since && Date.now() - answeredAt > LONGEST_SILENCE_MS) startAnew();
      const mine = (asking = new AbortController());
      const limit = setTimeout(() => mine.abort(), LONGEST_ANSWER_MS);
      const news = await getMapNews(since, provider, mine.signal, model).catch(() => undefined);
      clearTimeout(limit);
      if (asking !== mine) return; // stopped
      if (news) {
        since = news;
        answeredAt = Date.now();
        show(news);
      }
      next = setTimeout(() => {
        readIfOld(); // only now, so that the bands change behind the dots, not under them
        ask();
      }, ASK_AFTER_MS);
    }

    function stop() {
      clearTimeout(next);
      asking?.abort();
      asking = undefined;
    }

    function onVisibility() {
      stop();
      startAnew();
      if (!document.hidden) ask();
    }

    if (!document.hidden) ask();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVisibility);
      setDots([]);
    };
  }, [load]);

  const arrived = (code: string) => setDots((dots) => dots.filter((dot) => dot.code !== code));
  const hold = (code: string | null) => void (held.current = code);
  return { dots, arrived, hold };
}
