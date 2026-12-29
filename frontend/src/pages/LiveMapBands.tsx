// The Live map's flow bands: the apps on the left, the gateway in the middle, then the providers, "failed" and
// "refused". The thicker a band, the more it has of what's measured, requests or money, on one scale for the whole map.
import { createPopoverController, PopoverTrigger } from "@ui-sdk/react/popover";
import { useId, useRef, useState, type CSSProperties, type DOMAttributes } from "react";
import { Link } from "react-router";
import { otherAppsQuery, type AppTraffic, type LiveMap, type MapView, type Measure } from "../api";
import { appUsageLink, usageLink } from "../shared/appUsageLink";
import { counted, formatCount } from "../shared/formatCount";
import { formatMoney } from "../shared/formatMoney";
import { formatWholePercent } from "../shared/formatPercent";
import { mapOf, MEASURES } from "../shared/measures";
import { PROVIDER_LABELS } from "../shared/providers";
import { toned } from "../shared/metal/tones";
import type { Act } from "../shared/useAct";
import { useWidth } from "../shared/useWidth";
import { ChromeBand, ThreadsBand } from "./live-map/ChromeBand";
import { Dots, type Leg, type Route } from "./live-map/Dots";
import { BOX_WIDTH, GatewayBox, middleOf, waistOf, type Waist } from "./live-map/GatewayBox";
import { MovingLight } from "./live-map/MovingLight";
import { ProviderBox, stateOf, type BoxController, type StateWords } from "./live-map/ProviderBox";
import { HEIGHT, type DrawnBand, type Thread } from "./live-map/shapes";
import type { Dot } from "./live-map/useNews";
import { Veil } from "./live-map/Veil";
import "./live-map/bands.css";

// Sizes in pixels, as in the mockup (notes/ui/live-map-flow-bands.html), which is 1131 wide.
const MOCKUP_WIDTH = 1131;
const NARROWEST = 760; // below this the map scrolls sideways
const TOP = 14; // kept free above and below the apps
const THINNEST = 2; // so that the band of one request, or of a cent, is still there
const APP_ROW = { gap: 6, least: 19 }; // a row holds a band and a line of text
const MOST_APPS = 21; // the 20 biggest and an added one. For each blocked app that joins them the map gets higher
const END_ROW = { gap: 16, least: 54 }; // a row on the right holds two lines
const COLOURS = 5; // they repeat, so that neighbours always differ
const bandColour = (place: number) => `a${(place % COLOURS) + 1}`;

// How much there is of what's measured: to draw a band from, and as it's written.
interface Amount {
  value: number;
  shown: string; // like "$150.00"
  unit: string; // what follows it, like "a month"
}

// A row on the left: an app, all the other apps together, or the unknown keys.
interface LeftRow extends Amount {
  key: string;
  name: string;
  more: string; // what's said after its amount
  blocked?: string | null; // why its requests are refused now
  to?: string; // the page a click opens
  added?: boolean;
  threads?: { id: number; value: number }[]; // the other apps, each drawn as a thin band of its own
}

// A row on the right: what a provider answered, what failed there, or what the gateway refused.
interface RightRow extends Amount {
  key: string;
  name: string;
  under: string; // what follows the number
  state?: StateWords; // a provider's, beside its name
  provider?: LiveMap["providers"][number]["name"]; // a click on the row opens this provider's box
  bad?: boolean; // red
}

type Traffic = Pick<
  LiveMap,
  "apps" | "more_blocked" | "other_apps" | "other_apps_amount" | "gateway" | "providers"
> &
  MapView;

function sum(numbers: number[]) {
  return numbers.reduce((total, number) => total + number, 0);
}

// Money comes as a text that's only written, and as a number only for how thick to draw it.
const money = (measure: Measure, amount: string): Amount => ({
  value: Number(amount),
  shown: formatMoney(amount),
  unit: measure === "budget" ? "a month" : "spent",
});

const requested = (requests: number): Amount => ({
  value: requests,
  shown: formatCount(requests),
  unit: requests === 1 ? "request" : "requests",
});

function amountOf(measure: Measure, { requests, amount }: { requests: number; amount?: string }) {
  return amount === undefined ? requested(requests) : money(measure, amount);
}

function leftRows({ apps, other_apps, other_apps_amount, gateway, ...view }: Traffic): LeftRow[] {
  const { measure } = view;
  const numbers = (row: Omit<AppTraffic, "id">) => ({
    ...amountOf(measure, row),
    more: measure === "requests" ? `, ${formatCount(row.refused)} refused, ${formatCount(row.failed)} failed` : "",
  });
  const rows: LeftRow[] = apps.map((app) => ({
    key: `app ${app.id}`,
    name: app.name,
    ...numbers(app),
    to: appUsageLink(app.id, view.timeframe, view.provider, view.model),
    added: app.id === view.also,
    blocked: app.blocked,
  }));
  if (other_apps.length) {
    rows.push({
      key: "others",
      name: counted(other_apps.length, MEASURES[measure].others),
      ...numbers({
        requests: sum(other_apps.map((app) => app.requests)),
        refused: sum(other_apps.map((app) => app.refused)),
        failed: sum(other_apps.map((app) => app.failed)),
        amount: other_apps_amount,
      }),
      to: `/apps?${otherAppsQuery(view)}`, // the Apps page with only these
      threads: other_apps.map((app) => ({ id: app.id, value: Number(app.amount ?? app.requests) })),
    });
  }
  // A request with an unknown key is always refused. It has no budget and costs nothing.
  const unknown = gateway.unknown_key;
  if (unknown && measure === "requests") {
    rows.push({ key: "unknown", name: "Unknown key", ...numbers({ requests: unknown, refused: unknown, failed: 0 }) });
  }
  return rows;
}

function rightRows({ gateway, providers, measure }: Traffic): RightRow[] {
  const splitsFailed = measure === "requests"; // money is each provider's in one band
  const rows: RightRow[] = providers.map((provider) => ({
    key: provider.name,
    name: provider.label,
    ...amountOf(measure, { requests: provider.answered, amount: provider.amount }),
    // "answered" tells it from the same provider's row of failed ones.
    under: [splitsFailed && provider.failed > 0 && "answered", provider.models.join(", ")].filter(Boolean).join(" · "),
    state: stateOf(provider),
    provider: provider.name,
  }));
  if (!splitsFailed) return rows;
  for (const { name, label, failed } of providers) {
    if (failed) {
      rows.push({ key: `${name} failed`, name: label, ...requested(failed), under: "failed", bad: true });
    }
  }
  if (gateway.refused) {
    rows.push({ key: "refused", name: "Refused", ...requested(gateway.refused), under: "by the gateway", bad: true });
  }
  return rows;
}

// How thick each band is and how much room each row takes, at `scale` pixels a request or a dollar, on both sides
// alike.
function sizes(left: LeftRow[], right: RightRow[], gateway: number, scale: number) {
  // One request can be two tries (a backup, a retry). The right side is then drawn no higher than the gateway's
  // number is.
  const onRight = sum(right.map((row) => row.value));
  const rightScale = onRight > gateway ? (scale * gateway) / onRight : scale;
  // The thinnest band is seen to last, so that no band ends up thinner.
  const thickness = (pixels: number) => (row: Amount) => row.value && Math.max(THINNEST, row.value * pixels);
  const room = (row: typeof APP_ROW) => (band: number) => Math.max(band + row.gap, row.least);
  const leftBands = left.map(thickness(scale));
  const rightBands = right.map(thickness(rightScale));
  return { leftBands, leftRooms: leftBands.map(room(APP_ROW)), rightBands, rightRooms: rightBands.map(room(END_ROW)) };
}

// The largest scale at which every row still fits. For requests it's never more than the thinnest band's pixels for
// one, or a few would be drawn as thick as thousands. A dollar has no such size: a total of $3 fills the map as one of
// $3,000 does.
function fittingSizes(left: LeftRow[], right: RightRow[], gateway: number, measure: Measure, height: number) {
  let fits = 0;
  let tooBig = measure === "requests" ? THINNEST : height / (gateway || 1);
  for (let step = 0; step < 40; step++) {
    const scale = (fits + tooBig) / 2;
    const { leftRooms, rightRooms } = sizes(left, right, gateway, scale);
    if (sum(leftRooms) > height - 2 * TOP || sum(rightRooms) > height) {
      tooBig = scale;
    } else {
      fits = scale;
    }
  }
  return sizes(left, right, gateway, fits);
}

// Where each row of one side is, and where its band meets the gateway. The rows are centred on the map, and their
// bands are stacked at the gateway in the same order.
function places(bands: number[], rooms: number[], height: number) {
  let top = (height - sum(rooms)) / 2;
  let atGateway = (height - sum(bands)) / 2;
  return bands.map((band, i) => {
    const place = { band, room: rooms[i], middle: top + rooms[i] / 2, atGateway };
    top += rooms[i];
    atGateway += band;
    return place;
  });
}

type Place = ReturnType<typeof places>[number];

type Columns = ReturnType<typeof columns>;

// Where the apps' bands leave, where the gateway stands and where the bands on the right arrive.
function columns(width: number) {
  const within = (least: number, ofMockup: number) =>
    Math.min(ofMockup, Math.max(least, (width * ofMockup) / MOCKUP_WIDTH));
  // The names keep most of their room in a narrower card, and the bands give theirs up. They have a little more
  // than in the mockup, as a busy app's is written bigger.
  const start = within(300, 340);
  const end = width - within(244, 281);
  // The mockup's bands are 260 long on the left, of 424 on both sides together.
  const gateway = start + ((end - start - BOX_WIDTH) * 260) / 424;
  return { start, gateway, end };
}

// The other apps' parts of their band, one under the other. `after`: how many rows with a colour come before them.
function threadsOf(apps: Required<LeftRow>["threads"], height: number, after: number): Thread[] {
  const total = sum(apps.map((app) => app.value));
  let top = 0;
  return apps.map(({ id, value }, i) => {
    const thread = { id, colour: bandColour(after + i), top, height: (height * value) / total };
    top += thread.height;
    return thread;
  });
}

const hasBand = ({ shape }: DrawnBand) => shape.height > 0;

function bandsOnLeft(rows: LeftRow[], places: Place[], x: Columns, id: string): DrawnBand[] {
  return rows.map(({ key, threads }, i) => {
    const { band, middle, atGateway } = places[i];
    return {
      id: `${id}left${i}`,
      row: key,
      colour: key === "unknown" ? "band-red" : bandColour(i),
      place: i,
      shape: { x1: x.start, y1: middle - band / 2, x2: x.gateway, y2: atGateway, height: band },
      threads: threads && threadsOf(threads, band, i),
    };
  });
}

function bandsOnRight(rows: RightRow[], places: Place[], x: Columns, id: string): DrawnBand[] {
  return rows.map(({ key, bad }, i) => {
    const { band, middle, atGateway } = places[i];
    return {
      id: `${id}right${i}`,
      row: key,
      colour: bad ? "band-red" : "band-ok",
      place: i,
      shape: { x1: x.gateway + BOX_WIDTH, y1: atGateway, x2: x.end, y2: middle - band / 2, height: band },
    };
  });
}

type Side<Row> = { rows: Row[]; places: Place[]; bands: DrawnBand[] };

/** A new request's way over the map. What has no row to start from starts in the gateway. */
function routeOf(
  { code, wait, app_id, providers, status }: Dot,
  left: Side<LeftRow>,
  right: Side<RightRow>,
  x: Columns,
  waist: Waist
): Route {
  const rowOf = (key: string) => left.rows.findIndex((row) => row.key === key);
  const own = rowOf(app_id === null ? "unknown" : `app ${app_id}`);
  const start = own < 0 && app_id !== null ? rowOf("others") : own;
  const placeOf = (name: string) => right.rows.findIndex((row) => row.provider === name);
  const called = providers.filter((name) => placeOf(name) >= 0); // with a provider picked, only that one has a row
  const ends = called.map(placeOf);
  const atGateway = ({ atGateway, band }: Place) => atGateway + band / 2;
  const middle = middleOf(waist);

  const from = left.places[start];
  const first: Leg["way"] = from ? [[x.start, from.middle], [x.gateway, atGateway(from)]] : [];
  first.push([waist.barFrom, middle]);
  const ways = ends.map((end): Leg["way"] => [[x.end, right.places[end].middle]]);
  if (ways.length) {
    first.push([waist.barTo, middle], [x.gateway + BOX_WIDTH, atGateway(right.places[ends[0]])], ...ways.shift()!);
  }
  return {
    code,
    wait,
    colour: left.bands[start]?.colour ?? "band-ok",
    rows: [left.rows[start]?.key, ...ends.map((end) => right.rows[end].key)].filter((key) => key !== undefined),
    // Only the last provider can have answered.
    legs: [first, ...ways].map((way, i) => ({ way, isBad: status !== "done" || called[i] !== providers.at(-1) })),
  };
}

const leftNumbers = ({ name, shown, unit, more, blocked }: LeftRow) =>
  `${name}: ${shown} ${unit}${more}${blocked ? `. Blocked: ${blocked}` : ""}`;
const rightNumbers = ({ name, under, shown, unit }: RightRow) => `${name}, ${under}: ${shown} ${unit}`;

interface BandsProps {
  dots: Dot[]; // the new requests to draw
  onArrived: (code: string) => void; // one of them has
  onHold: (code: string | null) => void; // the one under the mouse
  isAdmin: boolean;
  act: Act;
}

export function LiveMapBands({ dots, onArrived, onHold, isAdmin, act, ...traffic }: Traffic & BandsProps) {
  const { apps, more_blocked: moreBlocked, gateway, measure, provider } = traffic;
  // The letters keep their size, and the bands stretch.
  const [box, measured] = useWidth();
  const width = Math.max(measured, NARROWEST);
  // The row under the mouse, and the one with the keyboard's focus. They're kept apart, so that the mouse passing
  // over another row doesn't lose the focused one.
  const [hovered, setHovered] = useState<string | null>(null);
  const [focused, setFocused] = useState<string | null>(null);
  const [providerBox] = useState<BoxController>(createPopoverController);
  const pointed = hovered ?? focused;
  const id = useId();

  const left = leftRows(traffic);
  const right = rightRows(traffic);
  const total = amountOf(measure, gateway);
  const own = left.slice(0, apps.length).filter((app) => app.value); // the apps with a band of their own
  const biggest = Math.max(0, ...own.map((app) => app.value));
  const height = HEIGHT + Math.max(0, apps.length - MOST_APPS) * APP_ROW.least;
  const { leftBands, leftRooms, rightBands, rightRooms } = fittingSizes(left, right, total.value, measure, height);
  const leftPlaces = places(leftBands, leftRooms, height);
  const rightPlaces = places(rightBands, rightRooms, height);
  const x = columns(width);
  const leftDrawn = bandsOnLeft(left, leftPlaces, x, id);
  const rightDrawn = bandsOnRight(right, rightPlaces, x, id);
  // Only what has a band meets the gateway and catches the light.
  const atBox = { left: leftDrawn.filter(hasBand), right: rightDrawn.filter(hasBand) };
  const waist = waistOf(x.gateway, height, atBox.left, atBox.right);
  const bands = [...atBox.left, ...atBox.right];
  // The bands' key: a map that was picked is drawn, and animated, anew if its numbers are others. The rows stay, with
  // the focus. Where a row leads to is no number, and it changes with the timeframe. Nor is an app's block or a
  // provider's state. A map that's only up to date again keeps its key, so its bands just change.
  const noNumbers = ["to", "blocked", "state"];
  const view = JSON.stringify([traffic.timeframe, measure, traffic.also, provider, traffic.model]);
  const numbers = JSON.stringify([left, right], (field, value) => (noNumbers.includes(field) ? undefined : value));
  const [opened, setOpened] = useState({ view, drawn: numbers });
  if (opened.view !== view) setOpened({ view, drawn: numbers });
  const { drawn } = opened;

  // A dot keeps the way it started on, also when the bands get other numbers meanwhile.
  const routes = useRef<Route[]>([]);
  routes.current = dots.map(
    (dot) =>
      routes.current.find(({ code }) => code === dot.code) ??
      routeOf(
        dot,
        { rows: left, places: leftPlaces, bands: leftDrawn },
        { rows: right, places: rightPlaces, bands: rightDrawn },
        x,
        waist
      )
  );
  const passed = new Set(routes.current.flatMap((route) => route.rows));

  function pointAtDot(route: Route | null) {
    onHold(route && route.code);
    setHovered(route && (route.rows[0] ?? null));
  }

  const now = `, ${formatCount(gateway.refused)} refused, ${formatCount(gateway.running)} running now`;
  const gatewayNumbers = `Gateway: ${total.shown} ${total.unit}${measure === "requests" ? now : ""}`;
  const said = new Map([
    ...left.map((row) => [row.key, leftNumbers(row)] as const),
    ...right.map((row) => [row.key, rightNumbers(row)] as const),
    ["gateway", gatewayNumbers] as const,
  ]).get(pointed ?? "");

  function atRest() {
    if (!total.value) return MEASURES[measure].none(mapOf(measure, provider, traffic.model));
    if (!own.length) return "Point at a band for its numbers.";
    const share = (sum(own.map((app) => app.value)) / total.value) * 100;
    return (
      `${counted(own.length, "app")} ${own.length === 1 ? "has its" : "have their"} own band: ` +
      `${formatWholePercent(share)}% of ${MEASURES[measure].all}. Point at a band for its numbers.`
    );
  }

  const point = (key: string) => ({
    onPointerEnter: () => setHovered(key),
    onPointerLeave: () => setHovered(null),
    onFocus: () => setFocused(key),
    onBlur: () => setFocused(null),
  });
  const flow = (key: string) => ({
    className: `flow toned ${pointed === key ? "hit" : ""} ${passed.has(key) ? "passed" : ""}`,
    ...point(key),
  });
  const oneIsPointedAt = Boolean(said) && pointed !== "gateway";

  return (
    <>
      <div className="map-box" ref={box}>
        <div className="map-drawing" style={{ width }}>
          <svg
            className={`bands ${oneIsPointedAt ? "one" : ""}`}
            // The bands' one sweep: from where the apps' begin to where the providers' end.
            style={{ "--from": `${x.start}px`, "--to": `${x.end}px` } as CSSProperties}
            width={width}
            height={height}
            role="group"
            aria-label={`${MEASURES[measure].bands} from apps through the gateway to providers`}
          >
            {left.map((row, i) => (
              <LeftBand
                key={row.key}
                row={row}
                place={leftPlaces[i]}
                x={x}
                band={leftDrawn[i]}
                size={row.value && Math.min(1, Math.sqrt(row.value / biggest))}
                events={flow(row.key)}
                drawn={drawn}
              />
            ))}
            <Link
              to={usageLink(traffic.timeframe, provider, traffic.model)}
              className="map-gateway"
              tabIndex={0} // without it, Safari's Tab key skips a link
              aria-label={gatewayNumbers}
              {...point("gateway")}
            >
              <title>See usage</title>
              <GatewayBox id={`${id}box`} waist={waist} {...atBox} total={total.shown} unit={total.unit} />
            </Link>
            {right.map((row, i) => (
              <RightBand
                key={row.key}
                row={row}
                place={rightPlaces[i]}
                x={x}
                band={rightDrawn[i]}
                width={width}
                events={flow(row.key)}
                drawn={drawn}
                box={providerBox}
                wordsId={`${id}words${row.key}`}
              />
            ))}
          </svg>
          <MovingLight key={drawn} bands={bands} waist={waist} height={height} />
          <Veil boxId={`${id}box`} waist={waist} {...atBox} pointed={pointed} />
          <Dots
            routes={routes.current}
            across={x.end - x.start}
            height={height}
            onPoint={pointAtDot}
            onArrived={onArrived}
          />
        </div>
        <ProviderBox
          controller={providerBox}
          providers={traffic.providers}
          wordsId={(name) => `${id}words${name}`}
          isAdmin={isAdmin}
          act={act}
        />
      </div>
      {moreBlocked > 0 && <p className="map-more">and {counted(moreBlocked, "more blocked app")}</p>}
      <div className="map-say">{said ?? atRest()}</div>
    </>
  );
}

interface RowProps<Row> {
  row: Row;
  place: Place;
  x: Columns;
  band: DrawnBand;
  events: DOMAttributes<Element> & { className: string }; // for pointing at it and focusing it
  drawn: string; // the key of its bands
}

// A row's band, which comes into view from left to right.
function Sweeping({ band }: { band: DrawnBand }) {
  if (!hasBand(band)) return null;
  return (
    <g className="sweep">
      <g className="metal">
        {band.threads ? <ThreadsBand {...band} threads={band.threads} /> : <ChromeBand {...band} />}
      </g>
    </g>
  );
}

// A row has no room for all of "too many requests: requests per minute" or "too many at once, try again", and
// "over budget: OpenAI" leaves more of it to the app's name than "over budget for OpenAI".
const shortly = (reason: string) => reason.split(/[:,]/)[0].replace(" for ", ": ");

// `size`: the square root of the row's amount beside the biggest app's, from 0 to 1. With the square root, a
// small app's name stays easy to read beside a big one's. The other apps together and the unknown keys don't
// set the scale, or they'd make every app's name small, and they stop at 1.
// A name is also never bigger than its row has room for: 15/19 of its height, so 15px in the lowest row.
function LeftBand({ row, place, x, band, size, events, drawn }: RowProps<LeftRow> & { size: number }) {
  const { room, middle } = place;
  const fits = Math.min(size, ((room * 15) / 19 - 13) / 4); // the size at which the name still fits its row
  const label = [leftNumbers(row), row.added && "Added"].filter(Boolean).join(". ");
  const shared = { ...events, "aria-label": label, style: toned(band.colour) };
  const drawing = (
    <>
      {/* Only as far as the bands begin, so that a band is pointed at by its own shape. */}
      <rect x={0} y={middle - room / 2} width={x.start} height={room} fill="transparent" />
      <Sweeping key={drawn} band={band} />
      <foreignObject x={16} y={middle - 9.5} width={x.start - 28} height={19}>
        <div className="map-label">
          <span
            className="map-name"
            title={row.name}
            style={{ fontSize: 13 + 4 * fits, fontWeight: Math.round(450 + 170 * fits) }}
          >
            {row.name}
          </span>
          {row.blocked ? (
            <span className="map-blocked" title={`Blocked: ${row.blocked}`}>
              {shortly(row.blocked)}
            </span>
          ) : (
            row.added && <span className="pill">Added</span>
          )}
          <span className="map-count" style={{ fontSize: 12.5 + 2.5 * fits }}>
            {row.shown}
          </span>
        </div>
      </foreignObject>
    </>
  );

  return row.to ? (
    <Link to={row.to} {...shared}>
      {drawing}
    </Link>
  ) : (
    <g tabIndex={0} role="group" {...shared}>
      {drawing}
    </g>
  );
}

// A provider's row is also the button of its box.
function RightBand({
  row,
  place,
  x,
  band,
  width,
  events,
  drawn,
  box,
  wordsId,
}: RowProps<RightRow> & { width: number; box: BoxController; wordsId: string }) {
  const { middle } = place;
  const second = `${row.shown} · ${row.under}`;

  const drawing = (
    <g
      tabIndex={0}
      role={row.provider ? "button" : "group"}
      {...events}
      aria-label={[rightNumbers(row), row.state?.words].filter(Boolean).join(". ")}
      style={toned(band.colour)}
    >
      <Sweeping key={drawn} band={band} />
      <foreignObject x={x.end + 14} y={middle - 16} width={width - x.end - 22} height={34}>
        <div className="map-end" id={wordsId}>
          <div>
            <span className={`map-name ${row.bad ? "bad" : ""}`} title={row.name}>
              {row.name}
            </span>
            {row.state && <span className={`map-state ${row.state.tone}`}>{row.state.words}</span>}
          </div>
          <div className="map-name" title={second}>
            {second}
          </div>
        </div>
      </foreignObject>
    </g>
  );

  return row.provider ? <PopoverTrigger controller={box} payload={row.provider} render={drawing} /> : drawing;
}
