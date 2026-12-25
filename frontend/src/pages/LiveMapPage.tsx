import { useAsyncOptions } from "@ui-sdk/react/async-options";
import {
  Combobox,
  ComboboxClear,
  ComboboxContent,
  ComboboxInput,
  ComboboxItem,
  ComboboxList,
  ComboboxStatus,
} from "@ui-sdk/react/combobox";
import { useCallback, useRef, useState, type ReactNode } from "react";
import { getApps, getLiveMap, type AppName, type AppRow, type LiveMap, type Me } from "../api";
import Icon from "../Icon";
import { foundBy } from "../shared/foundBy";
import { counted } from "../shared/formatCount";
import { formatDay } from "../shared/formatWhen";
import { LoadingCards } from "../shared/LoadingCards";
import PageHead from "../shared/PageHead";
import { DemoTag } from "../shared/DemoTag";
import { SEARCH_MAX_LENGTH, SEARCH_PAUSE_MS } from "../shared/SearchBox";
import { TimeframePicker, useTimeframe, type Timeframe } from "../shared/TimeframePicker";
import { Unreachable } from "../shared/Unreachable";
import { useKeptAddress } from "../shared/useKept";
import { useList } from "../shared/useList";
import { LiveMapBands } from "./LiveMapBands";
import { Tiles } from "./LiveMapTiles";
import { NoApps } from "./NoApps";
import "../shared/tables.css";
import "./LiveMapPage.css";

// How the page says each choice, and the period just as long before it, which the tiles compare with. A custom one
// has its dates in the card's heading, and "this period" beside each number.
const PERIODS = {
  hour: ["last hour", "hour"],
  day: ["last 24 hours", "24 hours"],
  "3-days": ["last 3 days", "3 days"],
  week: ["last 7 days", "7 days"],
  month: ["last 30 days", "30 days"],
  custom: ["this period", "period"],
};

function periodWords({ timeframe, from, to }: Timeframe) {
  const [period, length] = PERIODS[timeframe];
  const dates = from && to && (from === to ? formatDay(from) : `${formatDay(from)} to ${formatDay(to)}`);
  return { heading: dates || period, period, before: `vs the ${length} before` };
}

// The app the search added to the map, in the page's address (?also=…) beside the timeframe, and remembered too.
function useAddedApp(): [number | undefined, (app: number | undefined) => void] {
  const [read, pick] = useKeptAddress("live map added app", "also");
  const asked = Number(read("also"));
  // What can't be an app's id isn't sent on, so a wrong address shows the map without it.
  const also = Number.isInteger(asked) && asked > 0 && asked < 2 ** 31 ? asked : undefined;

  const setAlso = (app: number | undefined) => pick({ also: app?.toString() }); // the timeframe stays

  return [also, setAlso];
}

export default function LiveMapPage({ role }: { role: Me["role"] }) {
  const [timeframe, setTimeframe] = useTimeframe("live map", "3-days");
  const [also, setAlso] = useAddedApp();
  const [picked, setPicked] = useState<AppName | null>(null);
  // Both come back with their numbers, so the words and marks on the page are always those of the map shown.
  const load = useCallback(
    () => getLiveMap(timeframe, also).then((map) => ({ ...map, timeframe, also })),
    [timeframe, also]
  );
  // As for a searched list: another timeframe or app keeps the map until its answer comes, and a late one is dropped.
  const { list: page, reload } = useList(load);
  const words = periodWords(page.state === "loaded" ? page.data.timeframe : timeframe);
  // The search box names the added app: from the map, or as it was picked while that map is on its way. A map that
  // came without it, as when it's deleted by now, leaves the box empty.
  const shown = page.state === "loaded" ? page.data : undefined;
  const onItsWay = shown?.also !== also && picked?.id === also;
  const added = shown?.apps.find((app) => app.id === also) ?? (onItsWay ? picked : null);

  function add(app: AppName | null) {
    setPicked(app);
    setAlso(app?.id);
  }

  return (
    <div className="live-map">
      <PageHead
        title="Live map"
        description="Which apps are calling, and which provider is answering, as of when it was loaded."
      >
        <TimeframePicker value={timeframe} onPick={setTimeframe} />
      </PageHead>
      {page.state === "loading" && <LoadingCards />}
      {page.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
      {page.state === "loaded" &&
        (page.data.apps.length ? (
          <>
            {page.data.price_list === "demo" && <DemoTag />}
            <Tiles tiles={page.data.tiles} before={words.before} />
            <Traffic {...page.data} words={words} search={<AppSearch added={added} onPick={add} />} />
          </>
        ) : (
          <NoApps isAdmin={role === "admin"} />
        ))}
    </div>
  );
}

type Words = ReturnType<typeof periodWords>;
type Shown = LiveMap & { words: Words; also?: number };

// The apps with this text in their name, or in a developer's name or email, as many as the gateway gives at once.
// A deleted one is never on the map. They come last, so with one among them there's no other app left to ask for.
async function findApps(words: string) {
  const { apps, more } = await getApps(words.trim());
  return {
    items: apps.filter((app) => app.status !== "deleted"),
    hasMore: more && apps.at(-1)?.status !== "deleted",
  };
}

// A cut name or developer shows whole on hover.
const optionTitle = ({ name, found_by_developers }: AppRow) =>
  [name, foundBy(found_by_developers)].filter(Boolean).join(". ");

// A search whose pick is added to the map. The box names the added app, and its button takes it off again.
function AppSearch({ added, onPick }: { added: AppName | null; onPick: (app: AppName | null) => void }) {
  // As every list's search box: after typing stops, and at once when it's emptied.
  const search = useAsyncOptions(findApps, { debounce: SEARCH_PAUSE_MS, minLength: 1 });
  // After a failed search, what an earlier one found isn't offered.
  const found = search.status === "error" ? [] : search.items;
  const input = useRef<HTMLInputElement>(null);

  // After a pick the box keeps the focus. The name in it is selected, so that typing on replaces it.
  function selectName() {
    if (document.activeElement === input.current) input.current?.select();
  }

  function status() {
    if (!search.query.trim()) return "Type part of an app's name, or of a developer's name or email";
    if (search.status === "loading") return "Searching…";
    if (search.status === "error") return "Couldn't search the apps";
    if (!found.length) return "No apps match";
    if (search.hasMore) return `The first ${found.length} apps. Type more to narrow them down`;
    return counted(found.length, "app");
  }

  return (
    <Combobox<AppName>
      filter={false} // the gateway has searched
      status={search.status}
      value={added}
      onValueChange={onPick}
      onQueryChange={search.setQuery}
      onOpenChangeComplete={(open) => open || selectName()}
      itemToLabel={(app) => app.name}
      itemToValue={(app) => String(app.id)}
      isItemEqualToValue={(app, other) => app.id === other.id}
    >
      <div className="app-search">
        <ComboboxInput
          ref={input}
          aria-label="Add an app to the map"
          placeholder="Add an app: name or developer"
          maxLength={SEARCH_MAX_LENGTH}
          autoComplete="off"
          spellCheck={false}
          // The box holds the added app's name, which typing should replace. Tabbing into it selects the name by
          // itself, and this does it for a click. A part of the name that was dragged over stays selected.
          onMouseUp={(event) => {
            const { value, selectionStart, selectionEnd } = event.currentTarget;
            const chosen = selectionEnd! - selectionStart!;
            // All of it is still selected when the click was inside a selection, which only goes after this.
            if (value !== added?.name || (chosen > 0 && chosen < value.length)) return;
            event.preventDefault();
            event.currentTarget.select();
          }}
          // Enter doesn't wait for the pause, and asks again after a failed search.
          onKeyDown={(event) => event.key === "Enter" && search.status !== "idle" && search.reload()}
        />
        <ComboboxClear aria-label={added ? `Take ${added.name} off the map` : "Clear the search"}>
          <Icon>
            <path d="M18 6 6 18M6 6l12 12" />
          </Icon>
        </ComboboxClear>
      </div>
      <ComboboxContent className="app-found">
        <ComboboxStatus>{status()}</ComboboxStatus>
        <ComboboxList>
          {search.query.trim() &&
            found.map((app) => (
              <ComboboxItem key={app.id} value={app} label={app.name} title={optionTitle(app)}>
                <span>{app.name}</span>
                {app.found_by_developers.length > 0 && (
                  <span className="found-by">{foundBy(app.found_by_developers)}</span>
                )}
              </ComboboxItem>
            ))}
        </ComboboxList>
      </ComboboxContent>
    </Combobox>
  );
}

function Traffic({ search, words, ...traffic }: Shown & { search: ReactNode }) {
  return (
    <section className="card traffic">
      <div className="card-h">
        <h2>Traffic, {words.heading}</h2>
        {search}
        <span className="thicker">Thicker = more requests</span>
      </div>
      <LiveMapBands {...traffic} />
    </section>
  );
}
