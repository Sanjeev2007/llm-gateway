import type { Person } from "../api";
import "./tables.css";

// A rejected person is shown as "Blocked": they're the ones on the blocked list.
const LOOKS: Record<Person["status"], { word: string; tone: string }> = {
  waiting: { word: "Waiting", tone: "warn" },
  approved: { word: "Approved", tone: "ok" },
  rejected: { word: "Blocked", tone: "bad" },
  removed: { word: "Removed", tone: "" },
};

export function StatusPill({ status }: { status: Person["status"] }) {
  const { word, tone } = LOOKS[status];
  return <span className={`pill ${tone}`}>{word}</span>;
}

// A provider's state.
export function UpDownPill({ down }: { down: boolean }) {
  return <span className={`pill ${down ? "bad" : "ok"}`}>{down ? "Down" : "Up"}</span>;
}
