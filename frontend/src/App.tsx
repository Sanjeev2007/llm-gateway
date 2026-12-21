import { useEffect, useState } from "react";

interface HealthResponse {
  status: string;
  company_name: string;
  database: string;
}

type HealthState =
  | { kind: "loading" }
  | { kind: "ready"; data: HealthResponse }
  | { kind: "error"; message: string };

export default function App() {
  const [state, setState] = useState<HealthState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;

    async function fetchHealth() {
      try {
        const res = await fetch("/health");
        if (!res.ok) {
          throw new Error(`Gateway returned HTTP ${res.status}`);
        }
        const data: HealthResponse = await res.json();
        if (!cancelled) {
          setState({ kind: "ready", data });
        }
      } catch {
        if (!cancelled) {
          setState({
            kind: "error",
            message: "Cannot reach the gateway. Make sure the backend is running.",
          });
        }
      }
    }

    fetchHealth();
    return () => {
      cancelled = true;
    };
  }, []);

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
          <p className="error-line" role="alert">
            {state.message}
          </p>
        )}
      </section>
    </main>
  );
}
