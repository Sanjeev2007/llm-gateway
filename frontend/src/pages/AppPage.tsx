import { Tabs, TabsList, TabsPanel, TabsTab } from "@ui-sdk/react/tabs";
import { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router";
import { getApp, getAppUsage, type AppDetails, type Me, type Provider } from "../api";
import { DemoTag } from "../shared/DemoTag";
import { LoadingCards } from "../shared/LoadingCards";
import { NotFound } from "../shared/NotFound";
import PageHead from "../shared/PageHead";
import { useProvider } from "../shared/ProviderPicker";
import { TimeAgo } from "../shared/TimeAgo";
import type { Timeframe } from "../shared/TimeframePicker";
import { Unreachable } from "../shared/Unreachable";
import { useAct, type Act } from "../shared/useAct";
import { useAddress } from "../shared/useAddress";
import { useLoad } from "../shared/useLoad";
import { useOnScreen } from "../shared/useOnScreen";
import { useReloadOnVisit } from "../shared/useReloadOnVisit";
import Budgets from "./app/Budgets";
import BudgetThisMonth from "./app/BudgetThisMonth";
import DefaultModel from "./app/DefaultModel";
import Details from "./app/Details";
import Developers from "./app/Developers";
import GatewayKey from "./app/GatewayKey";
import Limits from "./app/Limits";
import UsageOfTimeframe, { useUsageTimeframe } from "./usage/UsageOfTimeframe";
import "./AppPage.css";

export interface PartProps {
  app: AppDetails;
  canChange: boolean; // an admin, on an app that isn't deleted. Others see values only.
  act: Act;
}

// Opened as /apps/1 for its usage, and as /apps/1?tab=settings.
export default function AppPage({ role }: { role: Me["role"] }) {
  const { appId = "" } = useParams();
  const load = useCallback(() => getApp(appId), [appId]);
  const [page, reload] = useLoad(load);

  // A hand-typed address can also be no app's id (bad_request), or reach no address of the gateway's: 404, or
  // 405 for /apps/1%2Frename, which is a change's address.
  if (page.state === "failed" && ([404, 405].includes(page.error.status) || page.error.type === "bad_request")) {
    return <NotFound what="App" to="/apps" list="Apps" />;
  }
  if (page.state === "loaded") {
    return <App app={page.data} isAdmin={role === "admin"} reload={reload} />;
  }
  return (
    <>
      {/* Until the app's name is known. */}
      <PageHead title="App" description="Its key, developers and budgets." />
      {page.state === "loading" ? <LoadingCards count={3} /> : <Unreachable underTitle onTryAgain={reload} />}
    </>
  );
}

function App({ app, isAdmin, reload }: { app: AppDetails; isAdmin: boolean; reload: (done?: string) => Promise<void> }) {
  const navigate = useNavigate();
  const onScreen = useOnScreen();
  const [address, changeAddress] = useAddress();
  const tab = address.get("tab") === "settings" ? "settings" : "usage";
  const askUsage = useCallback(
    (timeframe: Timeframe, provider?: Provider, model?: string) => getAppUsage(app.id, timeframe, provider, model),
    [app.id]
  );
  const [timeframe, setTimeframe] = useUsageTimeframe("app usage");
  const [provider, model, setProvider] = useProvider("app usage");
  // Counts the removals that replaced the key. The key section then starts again, without any key it held.
  const [newKeys, setNewKeys] = useState(0);

  // Going to the same address makes the app ask who's logged in again: their role may have changed.
  function goAgain(said?: string) {
    if (onScreen.current) {
      // Without the parameters, the tab and the timeframe would be lost.
      navigate({ search: window.location.search }, { replace: true });
    }
    return reload(said);
  }

  const act = useAct(reload, goAgain);

  // A link to one part of the settings, like an alert's, ends in #budgets or #limits: that part scrolls into view.
  // Followed while the page is open, it also loads the app again, because what's shown may be old.
  const { hash, key } = useLocation();
  useReloadOnVisit(() => hash && reload());
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView?.();
  }, [key]);

  function backToApps() {
    if (onScreen.current) {
      navigate("/apps");
    }
  }

  const part = { app, canChange: isAdmin && !app.deleted, act };

  return (
    <div className="app-page">
      {app.price_list === "demo" && <DemoTag />}
      <PageHead
        inner
        title={app.name}
        mark={app.deleted && <span className="pill bad">Deleted</span>}
        description={
          app.last_used ? (
            <>
              Last used <TimeAgo iso={app.last_used} />
            </>
          ) : (
            "Never used"
          )
        }
      />

      <Tabs
        value={tab}
        // The usage is the plain address, and the timeframe stays.
        onValueChange={(next) => changeAddress({ tab: next === "settings" ? "settings" : undefined })}
      >
        <TabsList aria-label="About this app">
          <TabsTab value="usage">Usage</TabsTab>
          <TabsTab value="settings">Settings</TabsTab>
        </TabsList>
        <TabsPanel value="usage">
          <div className="usage">
            <UsageOfTimeframe
              page="app usage"
              timeframe={timeframe}
              onPick={setTimeframe}
              provider={provider}
              model={model}
              onPickProvider={setProvider}
              ask={askUsage}
            />
            <BudgetThisMonth app={app} />
          </div>
        </TabsPanel>
        <TabsPanel value="settings">
          <div className="two-col">
            <div>
              <Details {...part} onDeleted={backToApps} />
              <GatewayKey key={newKeys} {...part} />
              <Developers {...part} onNewKey={() => setNewKeys((count) => count + 1)} />
            </div>
            <div>
              <Budgets {...part} />
              <Limits {...part} />
              <DefaultModel {...part} />
            </div>
          </div>
        </TabsPanel>
      </Tabs>
    </div>
  );
}
