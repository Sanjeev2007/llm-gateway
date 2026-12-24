import { Button } from "@ui-sdk/react/button";
import { DatePicker, DatePickerContent, DatePickerInput, DatePickerTrigger } from "@ui-sdk/react/date-picker";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@ui-sdk/react/select";
import { useCallback, useState } from "react";
import { Link } from "react-router";
import { getAudit, getAuditFilters, type AuditFilters, type AuditRecord, type Me } from "../api";
import { LoadingCards } from "../shared/LoadingCards";
import PageHead from "../shared/PageHead";
import { popUpRefusal } from "../shared/PopUp";
import { TableBox } from "../shared/TableBox";
import { Unreachable } from "../shared/Unreachable";
import { formatWhen } from "../shared/formatWhen";
import { useLoad } from "../shared/useLoad";
import "./AuditPage.css";

const DESCRIPTION = "Who did what and when. Kept forever.";

export default function AuditPage({ role }: { role: Me["role"] }) {
  // A viewer has no menu item for this page but can still type its address.
  if (role !== "admin") {
    return (
      <div className="state-box">
        <h1>Only admins can see the audit</h1>
        <Link className="btn" to="/">
          Go to Live map
        </Link>
      </div>
    );
  }
  return <Audit />;
}

function Audit() {
  const [filters, setFilters] = useState<AuditFilters>({});
  const load = useCallback(() => getAudit(filters), [filters]);
  const [first, reload] = useLoad(load);
  const [choices, reloadChoices] = useLoad(getAuditFilters);
  // What "Load more" has added, kept for each first page: older records only follow on from the page they were
  // asked from, and a late answer for another page changes nothing that is shown.
  const [more, setMore] = useState(new Map<unknown, AuditRecord[]>());

  function narrow(change: AuditFilters) {
    setFilters({ ...filters, ...change });
  }

  const page = first.state === "loaded" ? first.data : undefined;
  const added = more.get(page) ?? [];
  const records = page ? [...page.records, ...added] : [];
  // The first page's total. A later answer also counts records that arrived meanwhile, which "Load more" never reaches.
  const total = page?.total ?? 0;
  const filtered = Object.values(filters).some((value) => value !== undefined);
  const { who, kinds, gateway } = choices.state === "loaded" ? choices.data : { who: [], kinds: [], gateway: false };

  const failure = first.state === "failed" ? first.error : choices.state === "failed" ? choices.error : undefined;

  function tryAgain() {
    reloadChoices();
    return reload();
  }

  async function loadMore() {
    try {
      const next = await getAudit({ ...filters, before: records[records.length - 1].id });
      setMore((all) => new Map(all).set(page, [...added, ...next.records]));
    } catch (refusal) {
      popUpRefusal(refusal);
    }
  }

  if (first.state === "loaded" && total === 0 && !filtered) {
    return (
      <>
        <PageHead title="Audit" description={DESCRIPTION} />
        <div className="state-box audit-empty">
          <h2>Nothing has changed yet</h2>
          <p>Every change to apps, budgets, keys or people will be recorded here.</p>
        </div>
      </>
    );
  }

  let count = "";
  if (first.state === "loaded") {
    const all = total === 1 ? "1 entry" : `${total} entries`;
    count = records.length < total ? `${records.length} of ${total} entries` : all;
  }

  return (
    <>
      <PageHead
        title={
          <>
            Audit {count && <span className="count">{count}</span>}
          </>
        }
        description={DESCRIPTION}
      />
      <div className="card section audit">
        <div className="filters">
          <Pick
            label="Who"
            anything="Anyone"
            choices={[...who.map((name) => [name, name]), ...(gateway ? [["", "The gateway"]] : [])]}
            value={filters.who}
            onPick={(value) => narrow({ who: value })}
          />
          <Pick
            label="Kind of change"
            anything="Any kind of change"
            choices={kinds.map((kind) => [kind, kind])}
            value={filters.kind}
            onPick={(value) => narrow({ kind: value })}
          />
          <Day label="From date" onPick={(day) => narrow({ from: day })} />
          <span className="faint">to</span>
          <Day label="To date" onPick={(day) => narrow({ to: day })} />
        </div>
        {first.state === "loaded" && <Records records={records} />}
        {records.length < total && (
          <div className="more">
            <Button onClick={loadMore}>Load more</Button>
          </div>
        )}
      </div>
      {first.state === "loading" && <LoadingCards />}
      {failure &&
        (failure.type === "unreachable" ? <Unreachable onTryAgain={tryAgain} /> : <p role="alert">{failure.message}</p>)}
    </>
  );
}

// A list to pick one filter from. A choice's value is prefixed, so that no name can be mistaken for "anything":
// the gateway's value is empty.
function Pick({
  label,
  anything,
  choices,
  value,
  onPick,
}: {
  label: string;
  anything: string;
  choices: string[][];
  value: string | undefined;
  onPick: (value: string | undefined) => void;
}) {
  const items = [{ value: "any", label: anything }, ...choices.map(([it, name]) => ({ value: `=${it}`, label: name }))];
  return (
    <Select<string>
      items={items}
      value={value === undefined ? "any" : `=${value}`}
      onValueChange={(picked) => picked && onPick(picked === "any" ? undefined : picked.slice(1))}
    >
      <SelectTrigger aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {items.map((item) => (
          <SelectItem key={item.value} value={item.value}>
            {item.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function Day({ label, onPick }: { label: string; onPick: (day: string | undefined) => void }) {
  return (
    <DatePicker locale="en-GB" onValueChange={(day) => onPick((day as string | null) || undefined)}>
      <div data-slot="row">
        <DatePickerInput aria-label={label} placeholder="dd/mm/yyyy" />
        <DatePickerTrigger data-variant="ghost">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M8 2v4M16 2v4M3 10h18" />
            <rect width="18" height="18" x="3" y="4" rx="2" />
          </svg>
        </DatePickerTrigger>
      </div>
      <DatePickerContent />
    </DatePicker>
  );
}

function Records({ records }: { records: AuditRecord[] }) {
  return (
    <TableBox>
      <thead>
        <tr>
          {["When", "Who", "Kind", "What", "Change"].map((column) => (
            <th key={column}>{column}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {records.map((record) => (
          <tr key={record.id}>
            <td className="muted">{formatWhen(record.when)}</td>
            <td>{record.who ?? <span className="faint">gateway</span>}</td>
            <td>
              <span className="pill">{record.kind}</span>
            </td>
            <td>{record.what}</td>
            <td>
              {(record.from !== null || record.to !== null) && (
                <>
                  <span className="faint">{record.from ?? "—"} →</span> {record.to ?? "—"}
                </>
              )}
            </td>
          </tr>
        ))}
        {records.length === 0 && (
          <tr>
            <td colSpan={5} className="muted none">
              Nothing matches these filters
            </td>
          </tr>
        )}
      </tbody>
    </TableBox>
  );
}
