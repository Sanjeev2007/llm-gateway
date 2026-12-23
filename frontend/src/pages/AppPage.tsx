import { useCallback, useEffect, useRef } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { getApp, type AppDetails, type Me } from "../api";
import { DemoTag } from "../shared/DemoTag";
import { isStale } from "../shared/isStale";
import { LoadingCards } from "../shared/LoadingCards";
import PageHead from "../shared/PageHead";
import { popUp, popUpRefusal } from "../shared/PopUp";
import { TimeAgo } from "../shared/TimeAgo";
import { Unreachable } from "../shared/Unreachable";
import { useLoad } from "../shared/useLoad";
import Budgets from "./app/Budgets";
import Details from "./app/Details";
import Developers from "./app/Developers";
import GatewayKey from "./app/GatewayKey";
import "./AppPage.css";

/**
 * One change an admin makes. Says `message` when it worked, then does `then` (loads the page again),
 * and gives whether it worked. A refusal is said instead. The button that called this stays pending
 * until the returned promise settles.
 */
export type Act = (call: () => Promise<unknown>, message?: string, then?: () => unknown) => Promise<boolean>;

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
    return (
      <div className="state-box">
        <h1>App not found</h1>
        <p>Nothing here has that address.</p>
        <Link className="btn" to="/apps">
          Go to Apps
        </Link>
      </div>
    );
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

function App({ app, isAdmin, reload }: { app: AppDetails; isAdmin: boolean; reload: () => Promise<void> }) {
  const navigate = useNavigate();
  // An answer may arrive after the page was left, and mustn't bring it back.
  const onScreen = useRef(true);
  useEffect(() => {
    onScreen.current = true;
    return () => {
      onScreen.current = false;
    };
  }, []);

  const act: Act = async (call, message, then = reload) => {
    try {
      await call();
    } catch (refusal) {
      popUpRefusal(refusal);
      // Not after other refusals: an unreachable gateway would then take the whole page away.
      if (isStale(refusal)) {
        // Going to the same address makes the app ask who's logged in again: their role may have changed.
        if (onScreen.current) {
          navigate(".", { replace: true });
        }
        await reload();
      }
      return false;
    }
    if (message) {
      popUp(message);
    }
    await then();
    return true;
  };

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
      <div className="page-head">
        <div className="app-initial" aria-hidden="true">
          {initial.toUpperCase()}
        </div>
        <div>
          {/* A long name is cut, so the whole of it shows on hover. */}
          <h1 title={app.name}>
            <span>{app.name}</span>
            {app.deleted && <span className="pill">deleted</span>}
          </h1>
          <p>
            Last used <TimeAgo iso={app.last_used} />
          </p>
        </div>
      </div>

      <Details {...part} onDeleted={backToApps} />
      <GatewayKey {...part} />
      <Developers {...part} />
      <Budgets {...part} />
    </div>
  );
}
