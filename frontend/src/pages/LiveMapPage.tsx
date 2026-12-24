import { useCallback, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { getLiveMap, type LiveMap, type Me } from "../api";
import { formatDay } from "../shared/formatWhen";
import { LoadingCards } from "../shared/LoadingCards";
import PageHead from "../shared/PageHead";
import { MODE_WORDS } from "../shared/providers";
import { ProviderIcon } from "../shared/ProviderIcon";
import { TimeframePicker, useTimeframe, type Timeframe } from "../shared/TimeframePicker";
import { Unreachable } from "../shared/Unreachable";
import { useList } from "../shared/useList";
import { NoApps } from "./NoApps";
import "../shared/tables.css";
import "./LiveMapPage.css";

// How the page says each choice. A custom one says its dates in the title, and "these days" beside each number.
const PERIODS = {
  hour: "last hour",
  day: "last 24 hours",
  "3-days": "last 3 days",
  week: "last 7 days",
  month: "last 30 days",
  custom: "these days",
};

function periodWords({ timeframe, from, to }: Timeframe) {
  const period = PERIODS[timeframe];
  const dates = from && to && (from === to ? formatDay(from) : `${formatDay(from)} to ${formatDay(to)}`);
  return {
    title: dates || `the ${period}`,
    heading: dates || period,
    period,
    row: period[0].toUpperCase() + period.slice(1),
  };
}

export default function LiveMapPage({ role }: { role: Me["role"] }) {
  const [timeframe, setTimeframe] = useTimeframe("hour");
  // The timeframe comes back with its numbers, so the words on the page are always those of the map shown.
  const load = useCallback(() => getLiveMap(timeframe).then((map) => ({ ...map, timeframe })), [timeframe]);
  // As for a searched list: another timeframe keeps the map until its answer comes, and a late one is dropped.
  const { list: page, reload } = useList(load);
  const words = periodWords(page.state === "loaded" ? page.data.timeframe : timeframe);

  return (
    <div className="live-map">
      <PageHead
        title="Live map"
        description={`Which apps are calling, and which provider is answering. Shows ${words.title}, as of when it was loaded.`}
      >
        <TimeframePicker value={timeframe} onPick={setTimeframe} />
      </PageHead>
      {page.state === "loading" && <LoadingCards />}
      {page.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
      {page.state === "loaded" &&
        (page.data.apps.length ? (
          <Traffic {...page.data} words={words} />
        ) : (
          <NoApps isAdmin={role === "admin"} />
        ))}
    </div>
  );
}

type Words = ReturnType<typeof periodWords>;

function Traffic(traffic: LiveMap & { words: Words }) {
  return (
    <section className="card traffic">
      <div className="card-h">
        <h2>Traffic, {traffic.words.heading}</h2>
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
const NODE_WIDTH = 212;
const GATEWAY_WIDTH = 240;
const SIDE_GAP = 28;
const TOP = 40; // for the columns' titles
const APP_ROW_HEIGHT = 124;
const PROVIDER_ROW_HEIGHT = 146; // the fake provider's card has one row more
// The lines meet the gateway's card this far apart, or closer when there are so many that they'd leave it.
const LINE_GAP = 18;
const LINES_REACH = 100;
// An app's label starts right after its card. Halfway, the lines of many apps run too close to tell whose it is.
const APP_LABEL_MIDDLE = 50;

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

function TrafficMap({ apps, gateway, providers, words }: LiveMap & { words: Words }) {
  const map = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);

  useLayoutEffect(() => {
    const measure = () => setWidth(map.current?.clientWidth ?? 0);
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, []);

  const gatewayLeft = (width - GATEWAY_WIDTH) / 2;
  const providersLeft = width - SIDE_GAP - NODE_WIDTH;
  const rowsHeight = Math.max(apps.length * APP_ROW_HEIGHT, providers.length * PROVIDER_ROW_HEIGHT);
  const middle = TOP + rowsHeight / 2;
  // How far down the i-th of `count` things is, with all of them centred on the map's middle.
  const spread = (i: number, count: number, gap: number) => middle + (i - (count - 1) / 2) * gap;
  const appRow = (i: number) => spread(i, apps.length, APP_ROW_HEIGHT);
  const providerRow = (i: number) => spread(i, providers.length, PROVIDER_ROW_HEIGHT);
  const lineEnd = (i: number, count: number) => spread(i, count, Math.min(LINE_GAP, LINES_REACH / count));

  const lines: Line[] = [
    ...apps.map((app, i): Line => ({
      id: `app ${app.id}`,
      look: app.requests ? "flowing" : "quiet",
      from: [SIDE_GAP + NODE_WIDTH, appRow(i)],
      to: [gatewayLeft, lineEnd(i, apps.length)],
      label: app.refused ? `${app.refused.toLocaleString("en-US")} refused` : undefined,
      labelAt: [SIDE_GAP + NODE_WIDTH + APP_LABEL_MIDDLE, appRow(i)],
    })),
    ...providers.map((provider, i): Line => ({
      id: provider.name,
      look: provider.is_down ? "down" : provider.requests ? "flowing" : "quiet",
      from: [gatewayLeft + GATEWAY_WIDTH, lineEnd(i, providers.length)],
      to: [providersLeft, providerRow(i)],
      label: provider.requests ? counted(provider.requests, "request") : "no traffic",
      // Halfway, and a little above the line.
      labelAt: [
        (gatewayLeft + GATEWAY_WIDTH + providersLeft) / 2,
        (lineEnd(i, providers.length) + providerRow(i)) / 2 - 12,
      ],
    })),
  ];

  return (
    <div className="map-wrap" ref={map} style={{ height: TOP + rowsHeight }}>
      <div className="col-label" style={{ left: SIDE_GAP }}>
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
          left={SIDE_GAP}
          top={appRow(i)}
          icon={<Initial of={app.name} />}
          name={
            <Link to={`/apps/${app.id}`} title={app.name}>
              {app.name}
            </Link>
          }
          detail={counted(app.developers, "developer")}
          rows={{ [words.row]: app.requests ? counted(app.requests, "request") : "none" }}
        />
      ))}

      <Node
        className="gateway"
        left={gatewayLeft}
        top={middle}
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
          left={providersLeft}
          top={providerRow(i)}
          icon={<ProviderIcon {...provider} />}
          name={provider.label}
          detail={provider.models.join(", ")}
          pill={
            provider.mode ? (
              <span className="pill">Fake</span>
            ) : (
              <span className={`pill ${provider.is_down ? "bad" : "ok"}`}>{provider.is_down ? "Down" : "Up"}</span>
            )
          }
          rows={{
            ...(provider.mode && { Mode: MODE_WORDS[provider.mode] }),
            [`Failed, ${words.period}`]: provider.failed.toLocaleString("en-US"),
          }}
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
  icon: ReactNode;
  name: ReactNode;
  detail: string;
  pill?: ReactNode;
  rows: Record<string, string>;
}

function Node({ className = "", left, top, icon, name, detail, pill, rows }: NodeProps) {
  return (
    <div className={`node ${className}`} style={{ left, top }}>
      <div className="node-head">
        {icon}
        <div className="node-name">
          <b>{name}</b>
          <div className="sub" title={detail}>
            {detail}
          </div>
        </div>
        {pill}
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
