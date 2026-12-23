import { useLayoutEffect, useRef, useState } from "react";
import Icon from "../Icon";
import "./LiveMapPage.css";
import PageHead from "../shared/PageHead";
import "../shared/tables.css";

// Made-up numbers from the v5 prototype. Nothing on this page comes from the gateway.
const EXAMPLE = {
  switched: "12 requests switched to the backup in the last 5 min.",
  tiles: [
    {
      label: "Requests per minute",
      value: "184",
      change: "▲ 14%",
      good: true,
      compared: "vs last hour",
      trend: [150, 158, 149, 166, 171, 162, 178, 184],
    },
    {
      label: "Answered",
      value: "98.4%",
      change: "▼ 0.4 pts",
      good: false,
      compared: "vs last hour",
      trend: [99.1, 99, 98.9, 99.2, 98.8, 98.7, 98.6, 98.4],
      note: "refused 2 · failed 1, last 5 min",
    },
    {
      label: "Reply time, p95",
      value: "3.2 s",
      change: "▲ 0.3 s",
      good: false,
      compared: "vs last hour",
      trend: [2.8, 2.9, 2.9, 3.0, 2.8, 3.1, 3.0, 3.2],
      note: "median 1.5 s",
    },
    {
      label: "Spent this month",
      value: "$79.15",
      change: "30%",
      good: true,
      compared: "of $260.00 budget",
      trend: [8, 16, 22, 31, 40, 52, 64, 79.15],
      note: "under pace: day 20 of 31 · demo prices",
    },
  ],
  // An edge with no dotSeconds has next to no traffic: it's drawn dotted, with no moving dot.
  apps: [
    { name: "Survey chat", developers: "2 developers", now: "62 req/min", edge: "$0.38/min", dotSeconds: 1.6 },
    { name: "Response summariser", developers: "1 developer", now: "118 req/min", edge: "$0.71/min", dotSeconds: 2 },
    { name: "Market report writer", developers: "1 developer", now: "4 req/min", edge: "$0.06/min" },
  ],
  gateway: [
    ["Running", "7"],
    ["Refused, last 5 min", "9"],
    ["Avg. reply starts in", "0.6 s"],
  ],
  companies: [
    { name: "OpenAI", colour: "#10a37f", model: "gpt-6-luna", row: ["Answering", "88% ok"], edge: "148 req/min", dotSeconds: 1.4 },
    { name: "Anthropic", colour: "#c96442", model: "claude-haiku-5-5", row: ["Answering", "96% ok"], edge: "36 req/min · backup", dotSeconds: 1.4 },
    { name: "Northwind AI", colour: "#6b7280", model: "northwind-1", row: ["Mode", "Normal"], edge: "no traffic", fake: true },
  ],
  attention: [
    {
      warning: true,
      title: "Response summariser · Anthropic budget is low",
      text: "$8.40 of $30.00 left, below the $10.00 alert. At this rate it runs out on 28 Dec.",
    },
    {
      warning: true,
      title: "Response summariser is at its limit",
      text: '118 of 120 requests per minute. 6 requests were refused as "too many at once" in the last hour.',
    },
    {
      warning: false,
      title: "Market report writer hasn't been used in 3 months",
      text: "You could delete its key if nobody needs it.",
    },
  ],
  headroom: [
    { app: "Survey chat", used: 62, limit: 80 },
    { app: "Response summariser", used: 118, limit: 120 },
    { app: "Market report writer", used: 4, limit: 20 },
  ],
};

// Where things sit on the map, in pixels. The columns follow the map's width.
const NODE_WIDTH = 212;
const GATEWAY_WIDTH = 240;
const SIDE_GAP = 28;
const ROW_MIDDLES = [120, 250, 380];
const GATEWAY_MIDDLE = 221;

function Trend({ points, good }: { points: number[]; good: boolean }) {
  const low = Math.min(...points);
  const spread = Math.max(...points) - low || 1;
  const xy = points.map((point, i) => [
    (i * 92) / (points.length - 1) + 2,
    25 - ((point - low) / spread) * 22,
  ]);
  const [lastX, lastY] = xy[xy.length - 1];
  return (
    <svg className={good ? "trend good" : "trend bad"} width="96" height="28" aria-hidden="true">
      <polyline points={xy.join(" ")} />
      <circle cx={lastX} cy={lastY} r="2.5" />
    </svg>
  );
}

function curve(ax: number, ay: number, bx: number, by: number) {
  const middle = (ax + bx) / 2;
  return `M${ax},${ay} C${middle},${ay} ${middle},${by} ${bx},${by}`;
}

function TrafficMap() {
  const map = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);

  useLayoutEffect(() => {
    const measure = () => setWidth(map.current?.clientWidth ?? 0);
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, []);

  const gatewayLeft = (width - GATEWAY_WIDTH) / 2;
  const companiesLeft = width - SIDE_GAP - NODE_WIDTH;
  // The three edges on each side of the gateway meet it 18px apart.
  const port = (i: number) => GATEWAY_MIDDLE + (i - 1) * 18;
  const edges = [
    ...EXAMPLE.apps.map((app, i) => ({
      ...app,
      fake: false,
      from: [SIDE_GAP + NODE_WIDTH, ROW_MIDDLES[i]],
      to: [gatewayLeft, port(i)],
    })),
    ...EXAMPLE.companies.map((company, i) => ({
      ...company,
      from: [gatewayLeft + GATEWAY_WIDTH, port(i)],
      to: [companiesLeft, ROW_MIDDLES[i]],
    })),
  ];

  return (
    <div className="map-wrap" ref={map}>
      <div className="col-label" style={{ left: SIDE_GAP }}>
        Apps
      </div>
      <div className="col-label" style={{ left: gatewayLeft }}>
        Gateway
      </div>
      <div className="col-label" style={{ left: companiesLeft }}>
        AI companies
      </div>

      <svg className="edges" aria-hidden="true">
        {edges.map(({ name, from, to, dotSeconds, fake }) => {
          const path = curve(from[0], from[1], to[0], to[1]);
          return (
            <g key={name}>
              <path className={fake ? "edge quiet fake" : dotSeconds ? "edge" : "edge quiet"} d={path} />
              {dotSeconds && (
                <circle className="flow" r="3.5">
                  <animateMotion dur={`${dotSeconds}s`} repeatCount="indefinite" path={path} />
                </circle>
              )}
            </g>
          );
        })}
      </svg>

      {EXAMPLE.apps.map((app, i) => (
        <div className="node" key={app.name} style={{ left: SIDE_GAP, top: ROW_MIDDLES[i] }}>
          <div className="node-head">
            <div className="node-icon">{app.name[0]}</div>
            <div>
              <b>{app.name}</b>
              <div className="sub">{app.developers}</div>
            </div>
          </div>
          <div className="node-row">
            <span>Now</span>
            <b>{app.now}</b>
          </div>
        </div>
      ))}

      <div className="node gateway" style={{ left: gatewayLeft, top: GATEWAY_MIDDLE }}>
        <div className="node-head">
          <div className="node-icon">G</div>
          <div>
            <b>Gateway</b>
            <div className="sub">checks key, limits, budget</div>
          </div>
        </div>
        {EXAMPLE.gateway.map(([label, value]) => (
          <div className="node-row" key={label}>
            <span>{label}</span>
            <b>{value}</b>
          </div>
        ))}
      </div>

      {EXAMPLE.companies.map((company, i) => (
        <div className="node" key={company.name} style={{ left: companiesLeft, top: ROW_MIDDLES[i] }}>
          <div className="node-head">
            <div className="node-icon" style={{ background: company.colour }}>
              {company.name[0]}
            </div>
            <div className="node-name">
              <b>{company.name}</b>
              <div className="sub">{company.model}</div>
            </div>
            <span className={company.fake ? "pill" : "pill ok"}>{company.fake ? "fake" : "up"}</span>
          </div>
          <div className="node-row">
            <span>{company.row[0]}</span>
            <b>{company.row[1]}</b>
          </div>
        </div>
      ))}

      {edges.map(({ name, from, to, edge }) => (
        <div
          className="edge-label"
          key={name}
          style={{ left: (from[0] + to[0]) / 2, top: (from[1] + to[1]) / 2 - 12 }}
        >
          {edge}
        </div>
      ))}
    </div>
  );
}

export default function LiveMapPage() {
  return (
    <div className="live-map">
      <PageHead title="Live map" description="Which apps are calling, and which AI company is answering, right now.">
        <span className="example-tag">Preview: example numbers</span>
      </PageHead>

      <div className="health-line">
        <b>Running normally.</b> {EXAMPLE.switched}
      </div>

      <div className="tiles">
        {EXAMPLE.tiles.map((tile) => (
          <div className="card tile" key={tile.label}>
            <div className="sub">{tile.label}</div>
            <div className="tile-value">
              <span>{tile.value}</span>
              <Trend points={tile.trend} good={tile.good} />
            </div>
            <div className="sub">
              <span className={tile.good ? "change good" : "change bad"}>{tile.change}</span> {tile.compared}
            </div>
            {tile.note && <div className="note">{tile.note}</div>}
          </div>
        ))}
      </div>

      <section className="card traffic">
        <div className="card-h">
          <h2>Traffic now</h2>
          <div className="legend">
            <span>
              <i />
              Requests flowing
            </span>
            <span>
              <i className="down" />
              Company down
            </span>
            <span>
              <i className="idle" />
              No traffic
            </span>
          </div>
        </div>
        <TrafficMap />
      </section>

      <div className="lower">
        <section className="card">
          <div className="card-h">
            <h2>Needs attention</h2>
            <span className="count">{EXAMPLE.attention.length}</span>
          </div>
          <ul className="attention">
            {EXAMPLE.attention.map((item) => (
              <li className={item.warning ? "warning" : undefined} key={item.title}>
                <Icon>
                  {item.warning ? (
                    <path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3M12 9v4M12 17h.01" />
                  ) : (
                    <>
                      <circle cx="12" cy="12" r="10" />
                      <path d="M12 16v-4M12 8h.01" />
                    </>
                  )}
                </Icon>
                <div>
                  <b>{item.title}</b>
                  <div className="sub">{item.text}</div>
                </div>
              </li>
            ))}
          </ul>
        </section>

        <section className="card">
          <div className="card-h">
            <h2>Limit headroom</h2>
            <span className="sub">requests per minute</span>
          </div>
          <div className="headroom">
            {EXAMPLE.headroom.map(({ app, used, limit }) => (
              <div className={used / limit >= 0.95 ? "headroom-row full" : "headroom-row"} key={app}>
                <span>{app}</span>
                <span className="used">
                  {used} of {limit}
                </span>
                <div className="bar">
                  <i style={{ width: `${(used / limit) * 100}%` }} />
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
