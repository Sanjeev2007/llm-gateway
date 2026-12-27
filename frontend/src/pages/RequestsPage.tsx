import { useCallback, useEffect, useState } from "react";
import {
  getRequestGroups,
  getRequests,
  type Grouping,
  type PriceList,
  type RequestFilter,
  type RequestGroup,
  type RequestGroups,
  type RequestList,
  type RequestRow,
  type RequestStatus,
} from "../api";
import Icon from "../Icon";
import { DemoTag } from "../shared/DemoTag";
import { counted, formatCount } from "../shared/formatCount";
import { costLabel, formatCost } from "../shared/formatMoney";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { LoadMore } from "../shared/LoadMore";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { PickList } from "../shared/PickList";
import { PROVIDER_LABELS } from "../shared/providers";
import { formatTook, StatusPills } from "../shared/requestLooks";
import { SearchBox } from "../shared/SearchBox";
import { REQUEST_FIELDS } from "../shared/searchFields";
import { NoneRow, TableBox } from "../shared/TableBox";
import { TimeAgo } from "../shared/TimeAgo";
import { Unreachable } from "../shared/Unreachable";
import { useAddress } from "../shared/useAddress";
import { useKept } from "../shared/useKept";
import { useList } from "../shared/useList";
import "./RequestsPage.css";

const GROUPINGS = [
  { value: "all", label: "All" },
  { value: "app", label: "By app" },
  { value: "provider", label: "By provider" },
  { value: "model", label: "By model" },
] as const;

// "Any status" as v6 has it: the grouping beside it already says "All".
const STATUSES = [
  { value: "all", label: "Any status" },
  { value: "done", label: "Answered" },
  { value: "failed", label: "Failed" },
  { value: "refused", label: "Refused" },
  { value: "started", label: "Running" },
] as const;

const MORE_GROUPS = 50; // the gateway's page size

export default function RequestsPage() {
  const [search, setSearch] = useKept("requests search", "");
  const [picked, setPicked] = useKept<RequestStatus | "all">("requests status", "all");
  const status = picked === "all" ? undefined : picked;
  const [by, setBy] = useKept<Grouping | "all">("requests grouping", "all");
  const [opened, setOpened] = useKept<string[]>("requests open groups", []);
  const [show, setShow] = useKept("requests groups shown", MORE_GROUPS);
  // A link that searches, as an alert's (?search=Provider:openai): what it finds, of any status and not grouped.
  const [address, changeAddress] = useAddress();
  const linked = address.get("search");
  const [links, setLinks] = useState(0); // with each, the search box starts again and the list is asked again
  useEffect(() => {
    if (linked) {
      setSearch(linked);
      setPicked("all");
      setBy("all");
      closeGroups();
      setLinks((count) => count + 1);
      changeAddress({ search: undefined });
    }
  }, [linked]);
  // The requests themselves, or their groups. Not asked again when only `show` grows: "Load more" does that.
  const load = useCallback(
    (): Promise<RequestList | RequestGroups> =>
      by === "all" ? getRequests(search, undefined, undefined, status) : getRequestGroups(by, search, show, status),
    [by, search, status, links]
  );
  const { list: first, asking, firstPage, reload, loadMore } = useList(load);
  const list = first.state === "loaded" ? first.data : undefined;
  const requests = list && "requests" in list ? list.requests : undefined;
  const groups = list && "groups" in list ? list.groups : undefined;
  const none = (requests ?? groups)?.length === 0;
  // While a newer search is asked, what's shown isn't its answer: nothing is said about it yet.
  const narrowed = !!search || !!status;
  const noneYet = !asking && !narrowed && none;
  const noMatch = !asking && narrowed && none;

  const more = () =>
    loadMore<RequestList | RequestGroups>(
      async (shown) => {
        if ("requests" in shown) {
          return getRequests(search, shown.requests[shown.requests.length - 1].request_id, undefined, status);
        }
        const next = await getRequestGroups(by as Grouping, search, show + MORE_GROUPS, status);
        setShow(show + MORE_GROUPS);
        return next;
      },
      // Groups come from the start again, in place of those shown. Requests come behind those shown, and the count
      // stays the first page's.
      (shown, next) =>
        "requests" in shown && "requests" in next
          ? { ...shown, ...next, requests: [...shown.requests, ...next.requests] }
          : next
    );

  // Another search, status or grouping starts with every group closed: each open one would search all messages itself.
  function closeGroups() {
    setOpened([]);
    setShow(MORE_GROUPS);
  }

  function toggle(key: string) {
    setOpened(opened.includes(key) ? opened.filter((other) => other !== key) : [...opened, key]);
  }

  return (
    <>
      {list?.price_list === "demo" && <DemoTag />}
      <PageHead title="Requests" description="Every request, including refused ones. Newest first." />
      {/* The search box stays whatever the list does, so that it keeps what's typed. */}
      <div className="card section requests">
        <div className="filters">
          <SearchBox
            key={links}
            label="Search requests"
            placeholder="Request ID, words, App: or Developer:"
            start={search}
            onSearch={(words) => {
              closeGroups();
              setSearch(words);
            }}
            fields={REQUEST_FIELDS}
          />
          <PickList
            label="Status"
            items={[...STATUSES]}
            value={picked}
            onPick={(next) => {
              closeGroups();
              setPicked(next);
            }}
          />
          <PickList
            label="Grouping"
            items={[...GROUPINGS]}
            value={by}
            onPick={(next) => {
              closeGroups();
              setBy(next);
            }}
          />
          {/* Always there, so that a screen reader hears a new number. */}
          <p className="found muted" role="status">
            {!asking && !noneYet && howMany(list)}
          </p>
        </div>
        {requests && !noneYet && <Requests requests={requests} priceList={list!.price_list} noMatch={noMatch} />}
        {groups && noMatch && <p className="no-groups muted">No requests match</p>}
        {groups?.map((group) => {
          const key = keyOf(group);
          return (
            <Group
              key={key}
              group={group}
              search={search}
              status={status}
              open={opened.includes(key)}
              onToggle={() => toggle(key)}
            />
          );
        })}
        {list?.more && <LoadMore firstPage={firstPage} onPress={more} />}
      </div>
      {first.state === "loading" && <LoadingCards />}
      {first.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
      {noneYet && (
        <div className="state-box">
          <h2>No requests yet</h2>
          <p>Every request an app sends, including refused ones, will be listed here.</p>
        </div>
      )}
    </>
  );
}

// "128 requests", or "1,000+ requests". Nothing while there's no number.
function howMany(list: RequestList | RequestGroups | undefined) {
  if (list?.count === undefined) return null;
  return list.count_is_more ? `${formatCount(list.count)}+ requests` : counted(list.count, "request");
}

// Which requests are a group's, as the gateway is asked for them.
function filterOf(group: RequestGroup): RequestFilter {
  if ("app" in group) return { app: String(group.app?.id ?? "none") };
  const provider = group.provider ?? "none";
  // Without a provider there's no model to narrow by.
  if (!group.provider || group.model === undefined) return { provider };
  return { provider, model: group.model ?? "" }; // "": a last try without one
}

const keyOf = (group: RequestGroup) => Object.entries(filterOf(group)).join(" ");

interface GroupProps {
  group: RequestGroup;
  search: string;
  status?: RequestStatus;
  open: boolean;
  onToggle: () => void;
}

// A group's name and how many requests it has. A click opens it to those requests.
function Group({ group, search, status, open, onToggle }: GroupProps) {
  let name: string;
  let after: string | undefined; // beside the name, fainter
  if ("app" in group) {
    name = group.app?.name ?? "Unknown key";
    after = group.app?.deleted ? "(deleted)" : undefined;
  } else {
    name = group.provider ? PROVIDER_LABELS[group.provider] : "No provider";
    // By model: the model is the name, and its provider stands beside it.
    if (group.model) [name, after] = [group.model, name];
    else if (group.model === null && group.provider) after = "no model";
  }

  return (
    <div className="group">
      <h2>
        <button type="button" aria-expanded={open} onClick={onToggle}>
          <Icon>
            <path d="m9 18 6-6-6-6" />
          </Icon>
          <span>{name}</span>
          {after && <span className="faint">{after}</span>}
          <span className="count">{formatCount(group.requests)}</span>
        </button>
      </h2>
      {open && <GroupRequests filter={filterOf(group)} search={search} status={status} />}
    </div>
  );
}

// An open group's requests, 50 at a time, newest first.
function GroupRequests({ filter, search, status }: { filter: RequestFilter; search: string; status?: RequestStatus }) {
  // The filter is a new object on every drawing, so it goes by its text.
  const asked = JSON.stringify(filter);
  const load = useCallback(() => getRequests(search, undefined, JSON.parse(asked), status), [asked, search, status]);
  const { list: first, asking, firstPage, reload, loadMore } = useList(load);

  if (first.state === "loading") return <LoadingCards />;
  if (first.state === "failed") return <Unreachable underTitle onTryAgain={reload} />;
  const { requests, price_list, more } = first.data;
  const loadNext = () =>
    loadMore(
      (shown) => getRequests(search, shown.requests[shown.requests.length - 1].request_id, filter, status),
      (shown, next) => ({ ...next, requests: [...shown.requests, ...next.requests] })
    );

  return (
    <>
      <Requests requests={requests} priceList={price_list} noMatch={!asking} />
      {more && <LoadMore firstPage={firstPage} onPress={loadNext} />}
    </>
  );
}

interface RequestsProps {
  requests: RequestRow[];
  priceList: PriceList;
  noMatch: boolean; // the rows answer a search, so none says that nothing matches
}

function Requests({ requests, priceList, noMatch }: RequestsProps) {
  return (
    <TableBox>
      <thead>
        <tr>
          <th>Request</th>
          <th>Status</th>
          <th className="num">Tokens</th>
          <th className="num">{costLabel(priceList)}</th>
          <th className="num">Took</th>
          <th>Time</th>
          <th className="go" />
        </tr>
      </thead>
      <tbody>
        {noMatch && !requests.length && <NoneRow columns={7}>No requests match</NoneRow>}
        {requests.map((request) => (
          <LinkRow
            key={request.request_id}
            to={`/requests/${encodeURIComponent(request.request_id)}`}
            first={<App request={request} />}
          >
            <td>
              <StatusPills status={request.status} backup={request.backup} />
              {request.default_model && <span className="why">default · {request.default_model}</span>}
              {request.reason && <span className="why">{request.reason}</span>}
            </td>
            <td className="num">
              {request.tokens_in === null || request.tokens_out === null
                ? "—"
                : `${shortNumber(request.tokens_in)} → ${shortNumber(request.tokens_out)}`}
            </td>
            <td className="num">{cost(request, priceList)}</td>
            <td className="num muted">{formatTook(request.took_ms)}</td>
            <td className="muted">
              <TimeAgo iso={request.sent_at} />
            </td>
          </LinkRow>
        ))}
      </tbody>
    </TableBox>
  );
}

// The app, with the request's ID under it, cut in the middle.
function App({ request }: { request: RequestRow }) {
  const { app, request_id: id } = request;
  return (
    <NameCell
      name={app?.name ?? "unknown key"}
      unknown={!app}
      mark={app?.deleted && <span className="faint">(deleted)</span>}
      detail={<span title={id}>{id.length > 21 ? `${id.slice(0, 14)}…${id.slice(-6)}` : id}</span>}
    />
  );
}

// 994, 1.4k, 2.15M
function shortNumber(number: number) {
  if (number < 1000) return String(number);
  if (number < 1_000_000) return `${Number((number / 1000).toFixed(1))}k`;
  return `${Number((number / 1_000_000).toFixed(2))}M`;
}

// With demo prices in use, a request from before has no demo cost: its real one shows, and says so.
function cost({ demo_cost, real_cost }: RequestRow, priceList: PriceList) {
  if (priceList === "demo" && demo_cost !== null) return formatCost(demo_cost);
  return priceList === "demo" && real_cost !== null ? `${formatCost(real_cost)} real` : formatCost(real_cost);
}
