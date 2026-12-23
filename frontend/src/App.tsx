import { useEffect, useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router";
import TestPage from "./pages/TestPage";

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

        {state.kind === "error" && (
          <div role="alert">
            <h1 className="status-line">Can't reach the gateway</h1>
            <p className="error-text">
              The dashboard couldn't load this page. Requests from apps may still be working. Check
              that the gateway is running, then try again.
            </p>
            <button className="try-again" onClick={tryAgain}>
              Try again
            </button>
          </div>
        )}
      </section>
    </main>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {import.meta.env.DEV && <Route path="/test-page" element={<TestPage />} />}
        <Route path="*" element={<StatusPage />} />
      </Routes>
    </BrowserRouter>
  );
}
