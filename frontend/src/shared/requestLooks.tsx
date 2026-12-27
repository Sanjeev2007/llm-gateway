// How a request shows, on the list and on its own page.
import type { RequestStatus } from "../api";
import "./tables.css";

const LOOKS: Record<RequestStatus, { word: string; tone: string }> = {
  done: { word: "Done", tone: "ok" },
  refused: { word: "Refused", tone: "warn" },
  failed: { word: "Failed", tone: "bad" },
  started: { word: "Running", tone: "blue" },
};

/** The status, and "Backup" when another provider than the one asked for answered. */
export function StatusPills({ status, backup }: { status: RequestStatus; backup: boolean }) {
  const { word, tone } = LOOKS[status];
  return (
    <>
      <span className={`pill ${tone}`}>{word}</span>
      {backup && <span className="pill">Backup</span>}
    </>
  );
}

/** "840 ms" or "1.2 s", and "—" while there's no reply. */
export function formatTook(ms: number | null) {
  if (ms === null) return "—";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}
