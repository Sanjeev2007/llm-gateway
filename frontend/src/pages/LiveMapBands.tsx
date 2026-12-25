// The Live map's flow bands: the apps on the left, the gateway in the middle, then the providers, "failed" and
// "refused". The thicker a band, the more requests, on one scale for the whole map.
import { Fragment, useState, type CSSProperties, type DOMAttributes } from "react";
import { Link } from "react-router";
import { otherAppsQuery, type AppTraffic, type LiveMap } from "../api";
import { counted, formatCount } from "../shared/formatCount";
import { formatWholePercent } from "../shared/formatPercent";
import { MODE_WORDS } from "../shared/providers";
import type { Timeframe } from "../shared/TimeframePicker";
import { useWidth } from "../shared/useWidth";

// Sizes in pixels, as in the mockup (notes/ui/live-map-flow-bands.html), which is 1131 wide.
const MOCKUP_WIDTH = 1131;
const NARROWEST = 760; // below this the map scrolls sideways
const HEIGHT = 560;
const TOP = 14; // kept free above and below the apps
const GATEWAY = { width: 96, least: 72 }; // least: the height its three lines of text need
const THINNEST = 2; // so that the band of one request is still there
const APP_ROW = { gap: 6, least: 19 }; // a row holds a band and a line of text
const END_ROW = { gap: 16, least: 54 }; // a row on the right holds two lines
const COLOURS = 5; // they repeat, so that neighbours always differ
const bandColour = (place: number) => `a${(place % COLOURS) + 1}`;
// A sheen can't be seen on a band thinner than this, and hundreds of them would make the page slow.
const SHEEN_LEAST = 3;

// A row on the left: an app, all the other apps together, or the unknown keys.
interface LeftRow {
  key: string;
  name: string;
  requests: number;
  refused: number;
  failed: number;
  to?: string; // the page a click opens
  added?: boolean;
  threads?: AppTraffic[]; // the other apps, each drawn as a thin band of its own
}

// A row on the right: what a provider answered, what failed there, or what the gateway refused.
interface RightRow {
  key: string;
  name: string;
  requests: number;
  under: string; // what follows the number
  state?: { words: string; tone: "up" | "down" | "" }; // a provider's, beside its name
  bad?: boolean; // red
}

type Traffic = Pick<LiveMap, "apps" | "other_apps" | "gateway" | "providers"> & {
  timeframe: Timeframe; // of these numbers
  also?: number;
};

function sum(numbers: number[]) {
  return numbers.reduce((total, number) => total + number, 0);
}

function leftRows({ apps, other_apps, gateway, timeframe, also }: Traffic): LeftRow[] {
  const rows: LeftRow[] = apps.map((app) => ({
    ...app,
    key: `app ${app.id}`,
    to: `/apps/${app.id}`,
    added: app.id === also,
  }));
  if (other_apps.length) {
    rows.push({
      key: "others",
      name: counted(other_apps.length, "other busy app"),
      requests: sum(other_apps.map((app) => app.requests)),
      refused: sum(other_apps.map((app) => app.refused)),
      failed: sum(other_apps.map((app) => app.failed)),
      to: `/apps?${otherAppsQuery(timeframe, also)}`, // the Apps page with only these
      threads: other_apps,
    });
  }
  // A request with an unknown key is always refused.
  const unknown = gateway.unknown_key;
  if (unknown) {
    rows.push({ key: "unknown", name: "Unknown key", requests: unknown, refused: unknown, failed: 0 });
  }
  return rows;
}

function stateOf({ mode, is_down }: LiveMap["providers"][number]): RightRow["state"] {
  if (mode) return { words: `Fake · ${MODE_WORDS[mode]}`, tone: "" };
  return is_down ? { words: "Down", tone: "down" } : { words: "Up", tone: "up" };
}

function rightRows({ gateway, providers }: Traffic): RightRow[] {
  const rows: RightRow[] = providers.map((provider) => ({
    key: provider.name,
    name: provider.label,
    requests: provider.answered,
    // "answered" tells it from the same provider's row of failed ones.
    under: [provider.failed > 0 && "answered", provider.models.join(", ")].filter(Boolean).join(" · "),
    state: stateOf(provider),
  }));
  for (const { name, label, failed } of providers) {
    if (failed) {
      rows.push({ key: `${name} failed`, name: label, requests: failed, under: "failed", bad: true });
    }
  }
  if (gateway.refused) {
    rows.push({ key: "refused", name: "Refused", requests: gateway.refused, under: "by the gateway", bad: true });
  }
  return rows;
}

// How thick each band is and how much room each row takes, at `scale` pixels a request, on both sides alike.
function sizes(left: LeftRow[], right: RightRow[], gateway: number, scale: number) {
  // One request can be two tries (a backup, a retry). The right side is then drawn no higher than the gateway's
  // number is.
  const onRight = sum(right.map((row) => row.requests));
  const rightScale = onRight > gateway ? (scale * gateway) / onRight : scale;
  // The thinnest band is seen to last, so that no band with a request ends up thinner.
  const thickness = (pixels: number) => (row: { requests: number }) =>
    row.requests && Math.max(THINNEST, row.requests * pixels);
  const room = (row: typeof APP_ROW) => (band: number) => Math.max(band + row.gap, row.least);
  const leftBands = left.map(thickness(scale));
  const rightBands = right.map(thickness(rightScale));
  return { leftBands, leftRooms: leftBands.map(room(APP_ROW)), rightBands, rightRooms: rightBands.map(room(END_ROW)) };
}

// The largest scale at which every row still fits. Never more than the thinnest band's pixels for one request, or a
// few requests would be drawn as thick as thousands.
function fittingSizes(left: LeftRow[], right: RightRow[], gateway: number) {
  let fits = 0;
  let tooBig = THINNEST;
  for (let step = 0; step < 40; step++) {
    const scale = (fits + tooBig) / 2;
    const { leftRooms, rightRooms } = sizes(left, right, gateway, scale);
    if (sum(leftRooms) > HEIGHT - 2 * TOP || sum(rightRooms) > HEIGHT) {
      tooBig = scale;
    } else {
      fits = scale;
    }
  }
  return sizes(left, right, gateway, fits);
}

// Where each row of one side is, and where its band meets the gateway. The rows are centred on the map, and their
// bands are stacked at the gateway in the same order.
function places(bands: number[], rooms: number[]) {
  let top = (HEIGHT - sum(rooms)) / 2;
  let atGateway = (HEIGHT - sum(bands)) / 2;
  return bands.map((band, i) => {
    const place = { band, room: rooms[i], middle: top + rooms[i] / 2, atGateway };
    top += rooms[i];
    atGateway += band;
    return place;
  });
}

type Place = ReturnType<typeof places>[number];

// Where the apps' bands leave, where the gateway stands and where the bands on the right arrive.
function columns(width: number) {
  const within = (least: number, ofMockup: number) =>
    Math.min(ofMockup, Math.max(least, (width * ofMockup) / MOCKUP_WIDTH));
  // The names keep most of their room in a narrower card, and the bands give theirs up.
  const start = within(280, 330);
  const end = width - within(244, 281);
  // The mockup's bands are 260 long on the left, of 424 on both sides together.
  const gateway = start + ((end - start - GATEWAY.width) * 260) / 424;
  return { start, gateway, end };
}

function bandPath([x1, y1]: number[], [x2, y2]: number[], height: number) {
  const middle = (x1 + x2) / 2;
  return (
    `M${x1} ${y1}C${middle} ${y1} ${middle} ${y2} ${x2} ${y2}` +
    `V${y2 + height}C${middle} ${y2 + height} ${middle} ${y1 + height} ${x1} ${y1 + height}Z`
  );
}

interface Shape {
  from: number[]; // where the band's top edge starts
  to: number[]; // and ends
  height: number;
}

// One band, with a sheen over it if it's thick enough: darker at its edges and a streak of light a little above the
// middle, as on a polished tube.
function Band({ from, to, height }: Shape) {
  return (
    <>
      <path className="band" d={bandPath(from, to, height)} />
      {height >= SHEEN_LEAST && <Sheen from={from} to={to} height={height} />}
    </>
  );
}

// Slices of the band, one over the other, so that the light and the shade follow its curve. A thicker band has more
// of them, so that no steps show.
function Sheen({ from, to, height }: Shape) {
  const steps = Math.min(32, Math.ceil(height / 3) + 1);
  // From `top` to `bottom`, as parts of the thickness. All the steps together are as strong as `most`.
  const slice = (tone: string, most: number, top: number, bottom: number) => (
    <path
      className={tone}
      fillOpacity={1 - (1 - most) ** (1 / steps)}
      d={bandPath([from[0], from[1] + top * height], [to[0], to[1] + top * height], (bottom - top) * height)}
    />
  );
  return (
    <g className="sheen">
      {Array.from({ length: steps }, (_, i) => {
        const part = (i + 1) / steps;
        return (
          <Fragment key={i}>
            {slice("shade", 0.18, 0, 0.22 * part)}
            {slice("shade", 0.28, 1 - 0.4 * part, 1)}
            {slice("lit", 0.6, 0.34 - 0.24 * part, 0.34 + 0.3 * part)}
          </Fragment>
        );
      })}
    </g>
  );
}

const colour = (name: string) => ({ "--c": `var(--${name})` }) as CSSProperties;

function leftNumbers({ name, requests, refused, failed }: LeftRow) {
  return `${name}: ${counted(requests, "request")}, ${formatCount(refused)} refused, ${formatCount(failed)} failed`;
}

function rightNumbers({ name, under, requests }: RightRow) {
  return `${name}, ${under}: ${counted(requests, "request")}`;
}

export function LiveMapBands(traffic: Traffic) {
  const { apps, gateway } = traffic;
  // The letters keep their size, and the bands stretch.
  const [box, measured] = useWidth();
  const width = Math.max(measured, NARROWEST);
  // The row under the mouse, and the one with the keyboard's focus. They're kept apart, so that the mouse passing
  // over another row doesn't lose the focused one.
  const [hovered, setHovered] = useState<string | null>(null);
  const [focused, setFocused] = useState<string | null>(null);
  const pointed = hovered ?? focused;

  const left = leftRows(traffic);
  const right = rightRows(traffic);
  const { leftBands, leftRooms, rightBands, rightRooms } = fittingSizes(left, right, gateway.requests);
  const leftPlaces = places(leftBands, leftRooms);
  const rightPlaces = places(rightBands, rightRooms);
  const x = columns(width);
  // The bands' key: with other numbers they're drawn, and animated, anew. The rows stay, with the focus.
  const drawn = JSON.stringify([left, right]);

  const gatewayNumbers =
    `Gateway: ${counted(gateway.requests, "request")}, ${formatCount(gateway.refused)} refused, ` +
    `${formatCount(gateway.running)} running now`;
  const said = new Map([
    ...left.map((row) => [row.key, leftNumbers(row)] as const),
    ...right.map((row) => [row.key, rightNumbers(row)] as const),
    ["gateway", gatewayNumbers] as const,
  ]).get(pointed ?? "");

  function atRest() {
    if (!gateway.requests) return "No requests in this timeframe.";
    const own = apps.filter((app) => app.requests);
    if (!own.length) return "Point at a band for its numbers.";
    const share = (sum(own.map((app) => app.requests)) / gateway.requests) * 100;
    return (
      `${counted(own.length, "app")} ${own.length === 1 ? "has its" : "have their"} own band: ` +
      `${formatWholePercent(share)}% of all requests. Point at a band for its numbers.`
    );
  }

  const point = (key: string) => ({
    onPointerEnter: () => setHovered(key),
    onPointerLeave: () => setHovered(null),
    onFocus: () => setFocused(key),
    onBlur: () => setFocused(null),
  });
  const flow = (key: string) => ({ className: `flow ${pointed === key ? "hit" : ""}`, ...point(key) });
  // As high as the thicker side: deleted apps' requests have a band on the right only.
  const boxHeight = Math.max(sum(leftBands) + 16, sum(rightBands) + 16, GATEWAY.least);
  const centre = x.gateway + GATEWAY.width / 2;

  return (
    <>
      <div className="map-box" ref={box}>
        <svg
          className={`bands ${said && pointed !== "gateway" ? "one" : ""}`}
          // The bands' one sweep: from where the apps' begin to where the providers' end.
          style={{ "--from": `${x.start}px`, "--to": `${x.end}px` } as CSSProperties}
          width={width}
          height={HEIGHT}
          role="group"
          aria-label="Requests from apps through the gateway to providers"
        >
          {left.map((row, i) => (
            <LeftBand
              key={row.key}
              row={row}
              place={leftPlaces[i]}
              x={x}
              index={i}
              events={flow(row.key)}
              drawn={drawn}
            />
          ))}
          <g className="map-gateway" tabIndex={0} role="group" aria-label={gatewayNumbers} {...point("gateway")}>
            {/* Its shadow and lit edge lie under it, as a box of the page's own: Safari draws none on SVG's. */}
            <foreignObject x={x.gateway} y={(HEIGHT - boxHeight) / 2} width={GATEWAY.width} height={boxHeight}>
              <div className="map-cast" />
            </foreignObject>
            <rect x={x.gateway} y={(HEIGHT - boxHeight) / 2} width={GATEWAY.width} height={boxHeight} rx={10} />
            <text className="map-title" x={centre} y={HEIGHT / 2 - 8}>
              Gateway
            </text>
            <text x={centre} y={HEIGHT / 2 + 10}>
              {formatCount(gateway.requests)}
            </text>
            <text className="map-small" x={centre} y={HEIGHT / 2 + 26}>
              {gateway.requests === 1 ? "request" : "requests"}
            </text>
          </g>
          {right.map((row, i) => (
            <RightBand
              key={row.key}
              row={row}
              place={rightPlaces[i]}
              x={x}
              width={width}
              events={flow(row.key)}
              drawn={drawn}
            />
          ))}
        </svg>
      </div>
      <div className="map-say">{said ?? atRest()}</div>
    </>
  );
}

interface RowProps<Row> {
  row: Row;
  place: Place;
  x: ReturnType<typeof columns>;
  events: DOMAttributes<Element> & { className: string }; // for pointing at it and focusing it
  drawn: string; // the key of its bands
}

// `index`: the row's place from the top, which gives it its colour.
function LeftBand({ row, index, place, x, events, drawn }: RowProps<LeftRow> & { index: number }) {
  const { band, room, middle, atGateway } = place;
  const from = [x.start, middle - band / 2];
  const to = [x.gateway, atGateway];
  const label = [leftNumbers(row), row.added && "Added"].filter(Boolean).join(". ");
  const colourName = row.key === "unknown" ? "band-red" : bandColour(index);
  const shared = { ...events, "aria-label": label, style: colour(colourName) };
  const drawing = (
    <>
      {/* Only as far as the bands begin, so that a band is pointed at by its own shape. */}
      <rect x={0} y={middle - room / 2} width={x.start} height={room} fill="transparent" />
      {band > 0 && (
        <g key={drawn} className="sweep">
          {row.threads ? (
            // Flat: each thread is too thin for a sheen.
            <Threads apps={row.threads} total={row.requests} from={from} to={to} height={band} after={index} />
          ) : (
            <Band from={from} to={to} height={band} />
          )}
        </g>
      )}
      <foreignObject x={16} y={middle - 9.5} width={x.start - 28} height={19}>
        <div className="map-label">
          <span className="map-name" title={row.name}>
            {row.name}
          </span>
          {row.added && <span className="pill">Added</span>}
          <span className="map-count">{formatCount(row.requests)}</span>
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

function RightBand({ row, place, x, width, events, drawn }: RowProps<RightRow> & { width: number }) {
  const { band, middle, atGateway } = place;
  const second = `${formatCount(row.requests)} · ${row.under}`;

  return (
    <g
      tabIndex={0}
      role="group"
      {...events}
      aria-label={[rightNumbers(row), row.state?.words].filter(Boolean).join(". ")}
      style={colour(row.bad ? "band-red" : "band-ok")}
    >
      {band > 0 && (
        <g key={drawn} className="sweep">
          <Band from={[x.gateway + GATEWAY.width, atGateway]} to={[x.end, middle - band / 2]} height={band} />
        </g>
      )}
      <foreignObject x={x.end + 14} y={middle - 16} width={width - x.end - 22} height={34}>
        <div className="map-end">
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
}

interface ThreadsProps {
  apps: AppTraffic[];
  total: number; // of their requests
  from: number[];
  to: number[];
  height: number; // of all of them together
  after: number; // how many rows with a colour come before them
}

// All the other apps in one band: a thread per app, in the same five colours.
function Threads({ apps, total, from, to, height, after }: ThreadsProps) {
  let done = 0;
  return apps.map((app, i) => {
    const thread = (height * app.requests) / total;
    const path = bandPath([from[0], from[1] + done], [to[0], to[1] + done], thread);
    done += thread;
    return <path key={app.id} className="band" style={colour(bandColour(after + i))} d={path} />;
  });
}
