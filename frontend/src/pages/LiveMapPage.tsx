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
import { useCallback, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { getApps, getLiveMap, type AppName, type LiveMap, type Me } from "../api";
import Icon from "../Icon";
import { formatDay } from "../shared/formatWhen";
import { LoadingCards } from "../shared/LoadingCards";
import PageHead from "../shared/PageHead";
import { MODE_WORDS } from "../shared/providers";
import { ProviderIcon } from "../shared/ProviderIcon";
import { DemoTag } from "../shared/DemoTag";
import { TimeframePicker, useTimeframe, type Timeframe } from "../shared/TimeframePicker";
import { Unreachable } from "../shared/Unreachable";
import { useList } from "../shared/useList";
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

// The app the search added to the map, kept in the page's address (?also=…) beside the timeframe.
function useAddedApp(): [number | undefined, (app: number | undefined) => void] {
  const [address, setAddress] = useSearchParams();
  const asked = Number(address.get("also"));
  // What can't be an app's id isn't sent on, so a wrong address shows the map without it.
  const also = Number.isInteger(asked) && asked > 0 && asked < 2 ** 31 ? asked : undefined;

  function setAlso(app: number | undefined) {
    const changed = new URLSearchParams(address); // the timeframe stays
    if (app) {
      changed.set("also", String(app));
    } else {
      changed.delete("also");
    }
    setAddress(changed, { replace: true });
  }

  return [also, setAlso];
}

export default function LiveMapPage({ role }: { role: Me["role"] }) {
  const [timeframe, setTimeframe] = useTimeframe("hour");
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

// A search whose pick is added to the map. The box names the added app, and its button takes it off again.
function AppSearch({ added, onPick }: { added: AppName | null; onPick: (app: AppName | null) => void }) {
  // Half a second after typing stops, like every list's search box, and at once when it's emptied.
  const search = useAsyncOptions(findApps, { debounce: 500, minLength: 1 });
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
          maxLength={254} // the longest search the gateway takes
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
              <ComboboxItem key={app.id} value={app} label={app.name} title={app.name}>
                <span>{app.name}</span>
              </ComboboxItem>
            ))}
        </ComboboxList>
      </ComboboxContent>
    </Combobox>
  );
}

function Traffic({ search, ...traffic }: Shown & { search: ReactNode }) {
  return (
    <section className="card traffic">
      <div className="card-h">
        <h2>Traffic, {traffic.words.heading}</h2>
        {search}
        <div className="legend">
          <span>
            <i />
            Requests flowing
          </span>
          <span>
            <i className="down" />
            Provider down
          </span>
          <span>
            <i className="quiet" />
            No traffic
          </span>
        </div>
      </div>
      <TrafficMap {...traffic} />
    </section>
  );
}

// Where things sit on the map, in pixels. The columns follow the map's width.
const WIDE = { node: 232, gateway: 240, side: 28 };
// Below this width there's no room for lines between the cards. They're narrower then, and those of the apps and
// providers go without their first letter, so that the map still fits and their words stay whole.
const WIDE_FROM = 960;
const NARROW = { node: 196, gateway: 200, side: 10 };
const TOP = 40; // for the columns' titles
const ROW_HEIGHT = 72; // an app's card, with the room under it
const PROVIDER_ROW_HEIGHT = 80; // a provider's second line can take two
const GATEWAY_HEIGHT = 144; // the gateway's card, with a little room above and below
const MORE_HEIGHT = 32; // for the line that counts the apps not drawn
// The lines meet the gateway's card this far apart, or closer when there are so many that they'd leave it.
const LINE_GAP = 18;
const LINES_REACH = 100;
// An app's label starts right after its card. Halfway, the lines of many apps run too close to tell whose it is.
const APP_LABEL_MIDDLE = 60;
// With less than this between two columns, a label takes two lines, so that it stays off the cards.
const ONE_LINE_GAP = 120;

type Point = [x: number, y: number];

interface Line {
  id: string;
  look: "flowing" | "down" | "quiet";
  from: Point;
  to: Point;
  label?: string;
  labelAt: Point; // its middle
}

function counted(count: number, word: string) {
  return `${count.toLocaleString("en-US")} ${word}${count === 1 ? "" : "s"}`;
}

function TrafficMap({ apps, apps_not_shown, gateway, providers, words, also }: Shown) {
  const map = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);

  // After every drawing too: more apps can give the page a scrollbar, which takes width without a resize.
  useLayoutEffect(() => {
    const measure = () => setWidth(map.current?.clientWidth ?? 0);
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  });

  const size = width < WIDE_FROM ? NARROW : WIDE;
  const gatewayLeft = (width - size.gateway) / 2;
  const providersLeft = width - size.side - size.node;
  const gap = gatewayLeft - size.side - size.node; // between two columns
  // The gateway and the providers sit beside the first apps, so they're in sight however many apps there are.
  const sideHeight = Math.max(providers.length * PROVIDER_ROW_HEIGHT, GATEWAY_HEIGHT);
  const rowsHeight = Math.max(apps.length * ROW_HEIGHT, sideHeight);
  const middle = TOP + sideHeight / 2;
  // How far down the i-th of `count` things is, with all of them centred on `centre`.
  const spread = (i: number, count: number, gap: number, centre = middle) => centre + (i - (count - 1) / 2) * gap;
  // A few apps are centred on the gateway, and more of them go on downwards from the top.
  const appRow = (i: number) => spread(i, apps.length, ROW_HEIGHT, TOP + rowsHeight / 2);
  const providerRow = (i: number) => spread(i, providers.length, PROVIDER_ROW_HEIGHT);
  const lineEnd = (i: number, count: number) => spread(i, count, Math.min(LINE_GAP, LINES_REACH / count));

  const lines: Line[] = [
    ...apps.map((app, i): Line => ({
      id: `app ${app.id}`,
      look: app.requests ? "flowing" : "quiet",
      from: [size.side + size.node, appRow(i)],
      to: [gatewayLeft, lineEnd(i, apps.length)],
      label: app.refused ? `${app.refused.toLocaleString("en-US")} refused` : undefined,
      labelAt: [size.side + size.node + Math.min(APP_LABEL_MIDDLE, gap / 2), appRow(i)],
    })),
    ...providers.map((provider, i): Line => ({
      id: provider.name,
      look: provider.is_down ? "down" : provider.requests ? "flowing" : "quiet",
      from: [gatewayLeft + size.gateway, lineEnd(i, providers.length)],
      to: [providersLeft, providerRow(i)],
      label: provider.requests ? counted(provider.requests, "request") : "no traffic",
      // Halfway, and a little above the line.
      labelAt: [
        (gatewayLeft + size.gateway + providersLeft) / 2,
        (lineEnd(i, providers.length) + providerRow(i)) / 2 - 12,
      ],
    })),
  ];

  return (
    <div
      className={["map-wrap", size === NARROW && "narrow", gap < ONE_LINE_GAP && "tight"].filter(Boolean).join(" ")}
      ref={map}
      style={{ height: TOP + rowsHeight + (apps_not_shown ? MORE_HEIGHT : 0) }}
    >
      <div className="col-label" style={{ left: size.side }}>
        Apps
      </div>
      <div className="col-label" style={{ left: gatewayLeft }}>
        Gateway
      </div>
      <div className="col-label" style={{ left: providersLeft }}>
        Providers
      </div>

      <svg className="lines" aria-hidden="true">
        {lines.map((line) => (
          <LineDrawing key={line.id} {...line} />
        ))}
      </svg>

      {apps.map((app, i) => (
        <Node
          key={app.id}
          left={size.side}
          top={appRow(i)}
          width={size.node}
          icon={<Initial of={app.name} />}
          name={
            <Link to={`/apps/${app.id}`} title={app.name}>
              {app.name}
            </Link>
          }
          detail={`${counted(app.developers, "developer")} · ${app.requests ? counted(app.requests, "request") : "no requests"}`}
          end={app.id === also && <span className="pill added">Added</span>}
        />
      ))}
      {apps_not_shown > 0 && (
        <div className="more-apps" style={{ left: size.side, top: TOP + rowsHeight }}>
          +{apps_not_shown.toLocaleString("en-US")} more
        </div>
      )}

      <Node
        className="gateway"
        left={gatewayLeft}
        top={middle}
        width={size.gateway}
        icon={<Initial of="Gateway" />}
        name="Gateway"
        detail="checks key and budget"
        rows={{
          "Running now": gateway.running.toLocaleString("en-US"),
          [`Requests, ${words.period}`]: gateway.requests.toLocaleString("en-US"),
          [`Refused, ${words.period}`]: gateway.refused.toLocaleString("en-US"),
        }}
      />

      {providers.map((provider, i) => (
        <Node
          key={provider.name}
          className="provider"
          left={providersLeft}
          top={providerRow(i)}
          width={size.node}
          icon={<ProviderIcon {...provider} />}
          name={provider.label}
          detail={[provider.models.join(", "), provider.mode && MODE_WORDS[provider.mode]].filter(Boolean).join(" · ")}
          end={
            <div className="node-end">
              {provider.mode ? (
                <span className="pill">Fake</span>
              ) : (
                <span className={`pill ${provider.is_down ? "bad" : "ok"}`}>{provider.is_down ? "Down" : "Up"}</span>
              )}
              <span>{provider.failed.toLocaleString("en-US")} failed</span>
            </div>
          }
        />
      ))}

      {lines.map(
        ({ id, label, labelAt: [left, top] }) =>
          label && (
            <div className="line-label" key={id} style={{ left, top }}>
              {label}
            </div>
          )
      )}
    </div>
  );
}

function LineDrawing({ look, from: [ax, ay], to: [bx, by] }: Line) {
  const middle = (ax + bx) / 2;
  const path = `M${ax},${ay} C${middle},${ay} ${middle},${by} ${bx},${by}`;
  return (
    <g>
      <path className={`line ${look}`} d={path} />
      {look === "flowing" && (
        <circle className="dot" r="3.5">
          <animateMotion dur="2s" repeatCount="indefinite" path={path} />
        </circle>
      )}
    </g>
  );
}

function Initial({ of }: { of: string }) {
  const [initial] = of; // the first whole character, also when it takes two code units
  return (
    <span className="node-icon" aria-hidden="true">
      {initial.toUpperCase()}
    </span>
  );
}

interface NodeProps {
  className?: string;
  left: number;
  top: number; // the card's middle, where its line arrives
  width: number;
  icon: ReactNode;
  name: ReactNode;
  detail: string;
  end?: ReactNode; // at the right of the name
  rows?: Record<string, string>;
}

function Node({ className = "", left, top, width, icon, name, detail, end, rows = {} }: NodeProps) {
  return (
    <div className={`node ${className}`} style={{ left, top, width }}>
      <div className="node-head">
        {icon}
        <div className="node-name">
          <b>{name}</b>
          <div className="sub" title={detail}>
            {detail}
          </div>
        </div>
        {end}
      </div>
      {Object.entries(rows).map(([label, value]) => (
        <div className="node-row" key={label}>
          <span>{label}</span>
          <b>{value}</b>
        </div>
      ))}
    </div>
  );
}
