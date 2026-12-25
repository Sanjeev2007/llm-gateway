import { getUsage, type AppUsage, type PriceList, type Usage, type UsageTotals } from "../api";
import { DemoTag } from "../shared/DemoTag";
import { formatCount } from "../shared/formatCount";
import { formatCost } from "../shared/formatMoney";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { TableBox } from "../shared/TableBox";
import { TimeAgo } from "../shared/TimeAgo";
import { Unreachable } from "../shared/Unreachable";
import { useLoad } from "../shared/useLoad";
import "../shared/tiles.css";
import "./UsagePage.css";

const lastWeek = () => getUsage({ timeframe: "week" });

export default function UsagePage() {
  const [page, reload] = useLoad(lastWeek);

  return (
    <>
      {page.state === "loaded" && page.data.price_list === "demo" && <DemoTag />}
      <PageHead title="Usage" description="The last 7 days, added up from the request log." />
      {page.state === "loading" && <LoadingCards count={2} />}
      {page.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
      {page.state === "loaded" &&
        (page.data.apps.length === 0 ? (
          <div className="state-box">
            <h2>No usage yet</h2>
            <p>No app has sent a request in the last 7 days.</p>
          </div>
        ) : (
          <>
            <Tiles total={page.data.total} priceList={page.data.price_list} />
            <ByApp apps={page.data.apps} priceList={page.data.price_list} />
          </>
        ))}
    </>
  );
}

const costLabel = (priceList: PriceList) => (priceList === "demo" ? "Cost (demo)" : "Cost");

const costOf = (usage: UsageTotals, priceList: PriceList) =>
  formatCost(priceList === "demo" ? usage.demo_cost : usage.real_cost);

// Requests still running are neither answered nor not answered.
const finished = ({ done, refused, failed }: UsageTotals) => done + refused + failed;

/** "98.6%", and "–" when no request has finished. */
function answered(usage: UsageTotals) {
  return finished(usage) ? `${((usage.done / finished(usage)) * 100).toFixed(1)}%` : "–";
}

function Tiles({ total, priceList }: { total: UsageTotals; priceList: PriceList }) {
  return (
    <div className="usage-tiles">
      <Tile
        label={costLabel(priceList)}
        value={costOf(total, priceList)}
        note={priceList === "demo" ? `real ${formatCost(total.real_cost)}` : undefined}
      />
      <Tile
        label="Tokens"
        value={formatCount(total.tokens_in + total.tokens_out)}
        note={`${formatCount(total.tokens_in)} in · ${formatCount(total.tokens_out)} out`}
      />
      <Tile
        label="Requests"
        value={formatCount(total.requests)}
        note={`${formatCount(total.refused)} refused · ${formatCount(total.failed)} failed`}
      />
      <Tile
        label="Answered"
        value={answered(total)}
        note={`${formatCount(total.done)} of ${formatCount(finished(total))} finished`}
      />
    </div>
  );
}

function Tile({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="card tile">
      <div className="label">{label}</div>
      <div className="figure">{value}</div>
      {note && <div className="note">{note}</div>}
    </div>
  );
}

function ByApp({ apps, priceList }: { apps: Usage["apps"]; priceList: PriceList }) {
  return (
    <section className="card section usage-apps">
      <div className="card-h">
        <h2>By app</h2>
      </div>
      <TableBox>
        <thead>
          <tr>
            <th>App</th>
            <th className="num">Requests</th>
            <th className="num">Tokens</th>
            <th className="num">{costLabel(priceList)}</th>
            <th className="num">Answered</th>
            <th className="num">Last request</th>
            <th className="go" />
          </tr>
        </thead>
        <tbody>
          {apps.map((usage) => (
            <Row key={usage.app?.id ?? "no app"} usage={usage} priceList={priceList} />
          ))}
        </tbody>
      </TableBox>
    </section>
  );
}

function Row({ usage, priceList }: { usage: AppUsage; priceList: PriceList }) {
  const { app } = usage;
  const numbers = (
    <>
      <td className="num">{formatCount(usage.requests)}</td>
      <td className="num">{formatCount(usage.tokens_in + usage.tokens_out)}</td>
      <td className="num">{costOf(usage, priceList)}</td>
      <td className="num">{answered(usage)}</td>
      <td className="num muted">
        <TimeAgo iso={usage.last_request} />
      </td>
    </>
  );

  if (!app) {
    return (
      <tr>
        <td>
          {/* "unknown key" is what the Requests page calls them. */}
          <NameCell name="No app" detail="unknown key" unknown />
        </td>
        {numbers}
        <td className="go" />
      </tr>
    );
  }
  return (
    <LinkRow
      to={`/apps/${app.id}`}
      first={<NameCell name={app.name} mark={app.deleted && <span className="faint">(deleted)</span>} />}
    >
      {numbers}
    </LinkRow>
  );
}
