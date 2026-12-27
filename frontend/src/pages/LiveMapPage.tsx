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
import {
  SegmentedControl,
  SegmentedControlIndicator,
  SegmentedControlItem,
} from "@ui-sdk/react/segmented-control";
import { useCallback, useRef, useState, type ComponentProps, type ReactNode } from "react";
import {
  getApps,
  getLiveMap,
  type AppName,
  type AppRow,
  type Me,
  type Measure,
} from "../api";
import Icon from "../Icon";
import { appIdOf } from "../shared/appIdOf";
import { FieldWords } from "../shared/FieldWords";
import { foundBy } from "../shared/foundBy";
import { counted } from "../shared/formatCount";
import { LoadingCards } from "../shared/LoadingCards";
import type { AlertsNow } from "../shared/NotificationCenter";
import { MEASURES, measureOf } from "../shared/measures";
import { periodWords } from "../shared/periodWords";
import PageHead from "../shared/PageHead";
import { DemoTag } from "../shared/DemoTag";
import { useAct } from "../shared/useAct";
import { SEARCH_MAX_LENGTH, SEARCH_PAUSE_MS } from "../shared/SearchBox";
import { APP_FIELDS } from "../shared/searchFields";
import { NotCounted, ProviderPicker, useProvider } from "../shared/ProviderPicker";
import { PROVIDER_LABELS } from "../shared/providers";
import { TimeframePicker, useTimeframe } from "../shared/TimeframePicker";
import { Unreachable } from "../shared/Unreachable";
import { useKeptAddress } from "../shared/useKept";
import { useList } from "../shared/useList";
import { LiveMapBands } from "./LiveMapBands";
import { Tiles } from "./LiveMapTiles";
import { Headroom } from "./live-map/Headroom";
import { StatusLine } from "./live-map/StatusLine";
import { useNews } from "./live-map/useNews";
import { NoApps } from "./NoApps";
import "../shared/tables.css";
import "./LiveMapPage.css";

// The app the search added to the map, in the page's address (?also=…) beside the timeframe, and remembered too.
function useAddedApp(): [number | undefined, (app: number | undefined) => void] {
  const [read, pick] = useKeptAddress("live map added app", "also");
  const also = appIdOf(read("also")); // a wrong address shows the map without it

  const setAlso = (app: number | undefined) => pick({ also: app?.toString() }); // the timeframe stays

  return [also, setAlso];
}

// What the bands' thickness stands for, in the page's address too (?bands=…).
function useMeasure(): [Measure, (measure: Measure) => void] {
  const [read, pick] = useKeptAddress("live map bands", "bands");
  return [measureOf(read("bands")), (bands) => pick({ bands })];
}

interface LiveMapProps {
  role: Me["role"];
  alerts?: AlertsNow; // the bell's, for the status line
  onOpenAlerts: () => void;
}

export default function LiveMapPage({ role, alerts, onOpenAlerts }: LiveMapProps) {
  const [timeframe, setTimeframe] = useTimeframe("live map", "3-days");
  const [provider, model, setProvider] = useProvider("live map");
  const [measure, setMeasure] = useMeasure();
  const [also, setAlso] = useAddedApp();
  const [picked, setPicked] = useState<AppName | null>(null);
  // They come back with their numbers, so the words and marks on the page are always those of the map shown.
  const load = useCallback(async (byItself?: boolean) => {
    const view = { timeframe, provider, model, measure, also };
    const map = await getLiveMap(view, byItself);
    // The map of one provider can have no app while there are some, so then the list of apps says it.
    const noApps = !map.apps.length && !(provider && (await hasApps(byItself)));
    return { ...map, ...view, noApps };
  }, [timeframe, provider, model, measure, also]);
  // As for a searched list: another pick keeps the map until its answer comes, and a late one is dropped.
  const list = useList(load);
  const { list: page, reload } = list;
  const { dots, arrived, hold } = useNews(list, load, { timeframe, provider, model });
  const act = useAct(reload);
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
        description="Which apps are calling, and which provider is answering."
      />
      <div className="page-picks">
        <TimeframePicker value={timeframe} onPick={setTimeframe} />
        <ProviderPicker value={provider} model={model} onPick={setProvider} />
      </div>
      {/* Under the picks, which stay the first row, but it's about now whatever they say. */}
      <StatusLine alerts={alerts} onOpen={onOpenAlerts} />
      {page.state === "loading" && <LoadingCards />}
      {page.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
      {page.state === "loaded" &&
        (page.data.noApps ? (
          <NoApps isAdmin={role === "admin"} />
        ) : (
          <>
            {page.data.provider && <NotCounted model={page.data.model} />}
            {page.data.price_list === "demo" && <DemoTag />}
            <Tiles
              tiles={page.data.tiles}
              before={words.before}
              allOf={page.data.model && PROVIDER_LABELS[page.data.provider!]}
            />
            <Traffic
              {...page.data}
              words={words}
              dots={dots}
              onArrived={arrived}
              onHold={hold}
              isAdmin={role === "admin"}
              act={act}
            >
              <AppSearch added={added} onPick={add} />
              <MeasurePick value={measure} onPick={setMeasure} />
            </Traffic>
            <Headroom />
          </>
        ))}
    </div>
  );
}

type Words = ReturnType<typeof periodWords>;

// Whether there's an app that isn't deleted. Deleted ones come last, so the first one tells.
async function hasApps(byItself?: boolean) {
  const [first] = (await getApps("", undefined, "", byItself)).apps;
  return first !== undefined && first.status !== "deleted";
}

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
        <FieldWords input={input} fields={APP_FIELDS} />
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

function MeasurePick({ value, onPick }: { value: Measure; onPick: (measure: Measure) => void }) {
  return (
    <SegmentedControl
      aria-label="What the bands show"
      value={value}
      onValueChange={(next) => onPick(next as Measure)}
    >
      <SegmentedControlIndicator />
      {Object.entries(MEASURES).map(([measure, { label }]) => (
        <SegmentedControlItem key={measure} value={measure}>
          {label}
        </SegmentedControlItem>
      ))}
    </SegmentedControl>
  );
}

// `children`: what's picked in the card's head. The rest is what's drawn.
function Traffic({
  children,
  words,
  ...traffic
}: ComponentProps<typeof LiveMapBands> & { children: ReactNode; words: Words }) {
  const { heading, followsTimeframe, thicker } = MEASURES[traffic.measure];
  return (
    <section className="card traffic">
      <div className="card-h">
        <h2>{followsTimeframe ? `${heading}, ${words.heading}` : heading}</h2>
        {children}
        <span className="thicker">Thicker = {thicker}</span>
      </div>
      <LiveMapBands {...traffic} />
    </section>
  );
}
