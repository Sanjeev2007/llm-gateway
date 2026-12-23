import type { Person } from "../api";
import "./tables.css";

// A rejected person is shown as "blocked": they're the ones on the blocked list.
const LOOKS: Record<Person["status"], { word: string; tone: string }> = {
  waiting: { word: "waiting", tone: "warn" },
  approved: { word: "approved", tone: "ok" },
  rejected: { word: "blocked", tone: "bad" },
  removed: { word: "removed", tone: "" },
};

export function StatusPill({ status }: { status: Person["status"] }) {
  const { word, tone } = LOOKS[status];
  return <span className={`pill ${tone}`}>{word}</span>;
}
