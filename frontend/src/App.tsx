import { useEffect, useState } from "react";
import { BrowserRouter, Route, Routes, useNavigate } from "react-router";
import { GatewayError, logOut, whoAmI, type Me } from "./api";
import { AuthCard } from "./shared/AuthCard";
import Login from "./pages/Login";
import SignUp from "./pages/SignUp";
import TestPage from "./pages/TestPage";
import Waiting from "./pages/Waiting";

const CHECK_APPROVAL_EVERY_MS = 3000;

interface HealthResponse {
  status: string;
  company_name: string;
  database: string;
}

type HealthState =
  | { kind: "loading" }
  | { kind: "ready"; data: HealthResponse }
  | { kind: "error" };

async function loadHealth(): Promise<HealthState> {
  try {
    const res = await fetch("/health");
    if (!res.ok) {
      return { kind: "error" };
    }
    return { kind: "ready", data: await res.json() };
  } catch {
    return { kind: "error" };
  }
}

function Unreachable({ onTryAgain }: { onTryAgain: () => void }) {
  return (
    <div role="alert">
      <h1 className="status-line">Can't reach the gateway</h1>
      <p className="error-text">
        The dashboard couldn't load this page. Requests from apps may still be working. Check that
        the gateway is running, then try again.
      </p>
      <button className="try-again" onClick={onTryAgain}>
        Try again
      </button>
    </div>
  );
}

function StatusPage() {
  const [state, setState] = useState<HealthState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    loadHealth().then((loaded) => {
      if (!cancelled) {
        setState(loaded);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  async function tryAgain() {
    setState({ kind: "loading" });
    setState(await loadHealth());
  }

  return (
    <main className="health-page">
      <section className="health-card">
        {state.kind === "loading" && <p className="status-line">Checking gateway…</p>}

        {state.kind === "ready" && (
          <>
            <h1 className="status-line">
              {state.data.company_name} · gateway {state.data.status}
            </h1>
            <p className={state.data.database === "ok" ? "db-ok" : "db-down"}>
              Database: {state.data.database}
            </p>
          </>
        )}

        {state.kind === "error" && <Unreachable onTryAgain={tryAgain} />}
      </section>
    </main>
  );
}

// Which screen shows. "in" means logged in, which includes people still waiting for approval.
type Screen =
  | { kind: "loading" }
  | { kind: "unreachable" }
  | { kind: "out"; message?: string }
  | { kind: "in"; me: Me };

async function askWhoAmI(): Promise<Screen> {
  try {
    return { kind: "in", me: await whoAmI() };
  } catch (refusal) {
    if (!(refusal instanceof GatewayError) || refusal.type === "unreachable") {
      return { kind: "unreachable" };
    }
    return { kind: "out", message: refusal.type === "logged_out" ? "You've been logged out" : undefined };
  }
}

function Dashboard() {
  const [screen, setScreen] = useState<Screen>({ kind: "loading" });
  const navigate = useNavigate();
  const waiting = screen.kind === "in" && screen.me.status !== "approved";

  // Someone who turns out to be logged out always sees Login first, whatever the address was.
  function show(next: Screen) {
    if (next.kind === "out") {
      navigate("/", { replace: true });
    }
    setScreen(next);
  }

  useEffect(() => {
    if (screen.kind !== "loading") {
      return;
    }
    let cancelled = false;
    askWhoAmI().then((next) => {
      if (!cancelled) {
        show(next);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [screen.kind]);

  // The next check is only booked once the last one has answered, so they never overlap.
  useEffect(() => {
    if (!waiting) {
      return;
    }
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    function checkLater() {
      timer = setTimeout(async () => {
        const next = await askWhoAmI();
        if (stopped) {
          return;
        }
        if (next.kind !== "unreachable") {
          show(next);
        }
        checkLater();
      }, CHECK_APPROVAL_EVERY_MS);
    }
    checkLater();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [waiting]);

  function signedIn() {
    navigate("/", { replace: true });
    setScreen({ kind: "loading" });
  }

  async function onLogOut() {
    await logOut();
    navigate("/", { replace: true });
    setScreen({ kind: "out" });
  }

  switch (screen.kind) {
    case "loading":
      return (
        <AuthCard>
          <p className="auth-note">Loading…</p>
        </AuthCard>
      );
    case "unreachable":
      return (
        <main className="health-page">
          <section className="health-card">
            <Unreachable onTryAgain={() => setScreen({ kind: "loading" })} />
          </section>
        </main>
      );
    case "out":
      return (
        <Routes>
          <Route path="/signup" element={<SignUp onSignedIn={signedIn} />} />
          <Route path="*" element={<Login message={screen.message} onSignedIn={signedIn} />} />
        </Routes>
      );
    case "in":
      return waiting ? <Waiting username={screen.me.username} onLogOut={onLogOut} /> : <StatusPage />;
  }
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {import.meta.env.DEV && <Route path="/test-page" element={<TestPage />} />}
        <Route path="*" element={<Dashboard />} />
      </Routes>
    </BrowserRouter>
  );
}
