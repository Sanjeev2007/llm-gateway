import { useState } from "react";
import { getUsage, type AppUsage, type PriceList, type Usage } from "../api";
import { DemoTag } from "../shared/DemoTag";
import { formatCount } from "../shared/formatCount";
import { costLabel } from "../shared/formatMoney";
import { formatWhen } from "../shared/formatWhen";
import { LinkRow } from "../shared/LinkRow";
import { LoadMore } from "../shared/LoadMore";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { formatTook } from "../shared/requestLooks";
import { TableBox } from "../shared/TableBox";
import { TimeframePicker, type Timeframe } from "../shared/TimeframePicker";
import UsageOfTimeframe, { useUsageTimeframe } from "./usage/UsageOfTimeframe";
import { costOf, formatAnswered, formatUsageCost, tokensOf } from "./usage/usageWords";
import "./UsagePage.css";

// "By app" shows this many, and "Load more" this many more.
const FIRST_APPS = 12;
const MORE_APPS = 50;

export default function UsagePage() {
  const [timeframe, setTimeframe] = useUsageTimeframe("usage");

  return (
    <>
      <PageHead title="Usage" description="Added up from the request log.">
        <TimeframePicker value={timeframe} onPick={setTimeframe} />
      </PageHead>
      <div className="usage">
        <UsageOfTimeframe page="usage" timeframe={timeframe} ask={getUsage}>
          {(usage) => (
            <>
              {usage.price_list === "demo" && <DemoTag />}
              {usage.apps.length > 0 && (
                <ByApp apps={usage.apps} priceList={usage.price_list} timeframe={timeframe} />
              )}
            </>
          )}
        </UsageOfTimeframe>
      </div>
    </>
  );
}

function ByApp({ apps, priceList, timeframe }: { apps: Usage["apps"]; priceList: PriceList; timeframe: Timeframe }) {
  const [shown, setShown] = useState(FIRST_APPS);
  // An app's page opens on the same timeframe, also when this one is the default: it remembers one of its own.
  const search = `?${new URLSearchParams(Object.entries(timeframe))}`;

  return (
    <section className="card usage-apps">
      <div className="card-h">
        <h2>By app</h2>
        <span className="total">highest cost first</span>
      </div>
      <TableBox>
        <thead>
          <tr>
            <th>App</th>
            <th className="num">Requests</th>
            <th className="num">Tokens</th>
            <th className="num">{costLabel(priceList)}</th>
            <th className="num">Answered</th>
            <th className="num">Median reply</th>
            <th className="num">Last request</th>
            <th className="go" />
          </tr>
        </thead>
        <tbody>
          {apps.slice(0, shown).map((usage) => (
            <Row key={usage.app?.id ?? "no app"} usage={usage} priceList={priceList} search={search} />
          ))}
        </tbody>
      </TableBox>
      {/* The gateway has sent them all, so nothing is asked again. */}
      {apps.length > shown && <LoadMore firstPage={0} onPress={async () => setShown(shown + MORE_APPS)} />}
    </section>
  );
}

function Row({ usage, priceList, search }: { usage: AppUsage; priceList: PriceList; search: string }) {
  const { app } = usage;
  const numbers = (
    <>
      <td className="num">{formatCount(usage.requests)}</td>
      <td className="num">{formatCount(tokensOf(usage))}</td>
      <td className="num">{formatUsageCost(costOf(usage, priceList))}</td>
      <td className="num">{formatAnswered(usage)}</td>
      <td className="num">{formatTook(usage.median_ms)}</td>
      <td className="num muted">{formatWhen(usage.last_request)}</td>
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
      to={`/apps/${app.id}${search}`}
      first={<NameCell name={app.name} mark={app.deleted && <span className="faint">(deleted)</span>} />}
    >
      {numbers}
    </LinkRow>
  );
}
