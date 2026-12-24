import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@ui-sdk/react/select";
import { useCallback, useState } from "react";
import { getAudit, getAuditFilters, type AuditFilters, type AuditRecord } from "../api";
import { LoadingCards } from "../shared/LoadingCards";
import { LoadMore } from "../shared/LoadMore";
import PageHead from "../shared/PageHead";
import { SearchBox } from "../shared/SearchBox";
import { TableBox } from "../shared/TableBox";
import { TimeframePicker, useTimeframe } from "../shared/TimeframePicker";
import { Unreachable } from "../shared/Unreachable";
import { formatWhen } from "../shared/formatWhen";
import { useList } from "../shared/useList";
import { useLoad } from "../shared/useLoad";
import "./AuditPage.css";

const DESCRIPTION = "Who did what and when. Kept forever.";

export default function AuditPage() {
  const [filters, setFilters] = useState<AuditFilters>({});
  const [timeframe, setTimeframe] = useTimeframe("week");
  // The filters come back with their records, so what the page says about an empty list fits the list shown.
  const load = useCallback(
    () => getAudit({ ...filters, ...timeframe }).then((list) => ({ ...list, filters })),
    [filters, timeframe]
  );
  const { list: first, firstPage, reload, loadMore } = useList(load);
  const [choices, reloadChoices] = useLoad(getAuditFilters);

  function narrow(change: AuditFilters) {
    setFilters({ ...filters, ...change });
  }

  const page = first.state === "loaded" ? first.data : undefined;
  const records = page?.records ?? [];
  // The first page's total. A later answer also counts records that arrived meanwhile, which "Load more" never reaches.
  const total = page?.total ?? 0;
  const narrowed =
    page && (page.filters.who !== undefined || page.filters.kind !== undefined || Boolean(page.filters.search));
  const { who, kinds, gateway } = choices.state === "loaded" ? choices.data : { who: [], kinds: [], gateway: false };

  // An empty list can mean that nothing has ever changed, which only the choices say: they're from all of the audit.
  const loading = first.state === "loading" || (page !== undefined && total === 0 && choices.state === "loading");

  const failure = first.state === "failed" ? first.error : choices.state === "failed" ? choices.error : undefined;

  function tryAgain() {
    reloadChoices();
    return reload();
  }

  const more = () =>
    loadMore(
      (shown) => getAudit({ ...filters, ...timeframe, before: shown.records[shown.records.length - 1].id }),
      (shown, next) => {
        const records = [...shown.records, ...next.records];
        // The first page's total stays. But at the end the list is all there is, which is fewer than counted when
        // the oldest have left the timeframe meanwhile.
        return { ...shown, records, total: next.more ? shown.total : records.length };
      }
    );

  if (page && total === 0 && choices.state === "loaded" && !who.length && !gateway) {
    return (
      <>
        <PageHead title="Audit" description={DESCRIPTION} />
        <div className="state-box">
          <h2>Nothing has changed yet</h2>
          <p>Every change to apps, budgets, keys or people will be recorded here.</p>
        </div>
      </>
    );
  }

  let count = "";
  if (page && !loading) {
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
          <SearchBox
            label="Search the audit"
            placeholder="Search by what happened"
            onSearch={(search) => narrow({ search })}
          />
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
          <TimeframePicker value={timeframe} onPick={setTimeframe} />
        </div>
        {page && !loading && (
          <Records records={records} none={narrowed ? "Nothing matches these filters" : "Nothing changed in this timeframe"} />
        )}
        {records.length < total && <LoadMore firstPage={firstPage} onPress={more} />}
      </div>
      {loading && <LoadingCards />}
      {failure &&
        (failure.type === "unreachable" ? <Unreachable underTitle onTryAgain={tryAgain} /> : <p role="alert">{failure.message}</p>)}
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

function Records({ records, none }: { records: AuditRecord[]; none: string }) {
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
              {none}
            </td>
          </tr>
        )}
      </tbody>
    </TableBox>
  );
}
