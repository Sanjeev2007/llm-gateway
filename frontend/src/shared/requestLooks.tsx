// How a request shows, on the list and on its own page.
import type { RequestStatus } from "../api";
import "./tables.css";

const STATUS_TONES: Record<RequestStatus, string> = { done: "ok", refused: "warn", failed: "bad", started: "" };

/** The status, and "backup" when another company than the one asked for answered. */
export function StatusPills({ status, backup }: { status: RequestStatus; backup: boolean }) {
  return (
    <>
      <span className={`pill ${STATUS_TONES[status]}`}>{status}</span>
      {backup && <span className="pill">backup</span>}
    </>
  );
}

/** "840 ms" or "1.2 s", and "—" while there's no reply. */
export function formatTook(ms: number | null) {
  if (ms === null) return "—";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}
