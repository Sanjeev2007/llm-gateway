import { Button } from "@ui-sdk/react/button";
import { useState } from "react";
import { getUsage, getUsageCsv, type AppUsage, type PriceList, type Provider, type Usage } from "../api";
import { appUsageLink } from "../shared/appUsageLink";
import { DemoTag } from "../shared/DemoTag";
import { formatCount } from "../shared/formatCount";
import { costLabel } from "../shared/formatMoney";
import { formatWhen } from "../shared/formatWhen";
import { LinkRow } from "../shared/LinkRow";
import { LoadMore } from "../shared/LoadMore";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { popUpRefusal } from "../shared/PopUp";
import { useProvider } from "../shared/ProviderPicker";
import { formatTook } from "../shared/requestLooks";
import { TableBox } from "../shared/TableBox";
import type { Timeframe } from "../shared/TimeframePicker";
import AllBudgets from "./usage/AllBudgets";
import UsageOfTimeframe, { useUsageTimeframe } from "./usage/UsageOfTimeframe";
import { costOf, formatUsageCost } from "./usage/usageWords";
import "./UsagePage.css";

// "By app" shows this many, and "Load more" this many more.
const FIRST_APPS = 12;
const MORE_APPS = 50;

export default function UsagePage() {
  const [timeframe, setTimeframe] = useUsageTimeframe("usage");
  const [provider, model, setProvider] = useProvider("usage");

  return (
    <>
      <PageHead title="Usage" description="Added up from the request log." />
      <div className="usage">
        <UsageOfTimeframe
          page="usage"
          timeframe={timeframe}
          onPick={setTimeframe}
          provider={provider}
          model={model}
          onPickProvider={setProvider}
          ask={getUsage}
        >
          {(usage, shown) => (
            <>
              {usage.price_list === "demo" && <DemoTag />}
              {usage.apps.length > 0 && (
                <ByApp apps={usage.apps} priceList={usage.price_list} {...shown} />
              )}
              {/* Of this budget month, whatever is picked above. */}
              <AllBudgets />
            </>
          )}
        </UsageOfTimeframe>
      </div>
    </>
  );
}

// The link is made only once the file is here, so that a refusal is never saved as one.
async function downloadCsv(timeframe: Timeframe, provider?: Provider, model?: string) {
  try {
    const { name, content } = await getUsageCsv(timeframe, provider, model);
    const link = document.createElement("a");
    link.href = URL.createObjectURL(content);
    link.download = name;
    link.click();
    // Not at once: a browser may still be reading it.
    setTimeout(() => URL.revokeObjectURL(link.href));
  } catch (refusal) {
    popUpRefusal(refusal);
  }
}

interface ByAppProps {
  apps: Usage["apps"];
  priceList: PriceList;
  timeframe: Timeframe;
  provider?: Provider;
  model?: string;
}

function ByApp({ apps, priceList, timeframe, provider, model }: ByAppProps) {
  const [shown, setShown] = useState(FIRST_APPS);

  return (
    <section className="card usage-apps">
      <div className="card-h">
        <h2>By app</h2>
        <span className="total">highest cost first</span>
        <Button onClick={() => downloadCsv(timeframe, provider, model)}>Download CSV</Button>
      </div>
      <TableBox>
        <thead>
          <tr>
            <th>App</th>
            <th className="num">Requests</th>
            <th className="num">Tokens in</th>
            <th className="num">Tokens out</th>
            <th className="num">{costLabel(priceList)}</th>
            <th className="num">Median reply</th>
            <th className="num">Last request</th>
            <th className="go" />
          </tr>
        </thead>
        <tbody>
          {apps.slice(0, shown).map((usage) => (
            <Row
              key={usage.app?.id ?? "no app"}
              usage={usage}
              priceList={priceList}
              timeframe={timeframe}
              provider={provider}
              model={model}
            />
          ))}
        </tbody>
      </TableBox>
      {/* The gateway has sent them all, so nothing is asked again. */}
      {apps.length > shown && <LoadMore firstPage={0} onPress={async () => setShown(shown + MORE_APPS)} />}
    </section>
  );
}

function Row({ usage, priceList, timeframe, provider, model }: Omit<ByAppProps, "apps"> & { usage: AppUsage }) {
  const { app } = usage;
  const numbers = (
    <>
      <td className="num">{formatCount(usage.requests)}</td>
      <td className="num">{formatCount(usage.tokens_in)}</td>
      <td className="num">{formatCount(usage.tokens_out)}</td>
      <td className="num">{formatUsageCost(costOf(usage, priceList))}</td>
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
      to={appUsageLink(app.id, timeframe, provider, model)}
      first={<NameCell name={app.name} mark={app.deleted && <span className="faint">(deleted)</span>} />}
    >
      {numbers}
    </LinkRow>
  );
}
