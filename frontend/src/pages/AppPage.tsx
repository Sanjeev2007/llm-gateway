import { useCallback, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { getApp, type AppDetails, type Me } from "../api";
import { Crumb } from "../shared/Crumb";
import { DemoTag } from "../shared/DemoTag";
import { LoadingCards } from "../shared/LoadingCards";
import { NotFound } from "../shared/NotFound";
import PageHead from "../shared/PageHead";
import { TimeAgo } from "../shared/TimeAgo";
import { Unreachable } from "../shared/Unreachable";
import { useAct, type Act } from "../shared/useAct";
import { useLoad } from "../shared/useLoad";
import { useOnScreen } from "../shared/useOnScreen";
import Budgets from "./app/Budgets";
import Details from "./app/Details";
import Developers from "./app/Developers";
import GatewayKey from "./app/GatewayKey";
import "./AppPage.css";

export interface PartProps {
  app: AppDetails;
  canChange: boolean; // an admin, on an app that isn't deleted. Others see values only.
  act: Act;
}

// Opened as /apps/1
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
      {page.state === "loading" ? <LoadingCards count={3} /> : <Unreachable onTryAgain={reload} />}
    </>
  );
}

function App({ app, isAdmin, reload }: { app: AppDetails; isAdmin: boolean; reload: (done?: string) => Promise<void> }) {
  const navigate = useNavigate();
  const onScreen = useOnScreen();
  // Counts the removals that replaced the key. The key section then starts again, without any key it held.
  const [newKeys, setNewKeys] = useState(0);

  // Going to the same address makes the app ask who's logged in again: their role may have changed.
  function goAgain(said?: string) {
    if (onScreen.current) {
      navigate(".", { replace: true });
    }
    return reload(said);
  }

  const act = useAct(reload, goAgain);

  function backToApps() {
    if (onScreen.current) {
      navigate("/apps");
    }
  }

  const part = { app, canChange: isAdmin && !app.deleted, act };
  const [initial] = app.name; // the first whole character, also when it takes two code units

  return (
    <div className="app-page">
      {app.price_list === "demo" && <DemoTag top />}
      <Crumb name={app.name} />
      <div className="page-head">
        <div className="app-initial" aria-hidden="true">
          {initial.toUpperCase()}
        </div>
        <div>
          {/* A long name is cut, so the whole of it shows on hover. */}
          <h1 title={app.name}>
            <span>{app.name}</span>
            {app.deleted && <span className="pill">Deleted</span>}
          </h1>
          <p>
            {app.last_used ? (
              <>
                Last used <TimeAgo iso={app.last_used} />
              </>
            ) : (
              "Never used"
            )}
          </p>
        </div>
      </div>

      <Details {...part} onDeleted={backToApps} />
      <GatewayKey key={newKeys} {...part} />
      <Developers {...part} onNewKey={() => setNewKeys((count) => count + 1)} />
      <Budgets {...part} />
    </div>
  );
}
