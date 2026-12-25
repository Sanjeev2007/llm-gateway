import { useCallback } from "react";
import { getRequests, type PriceList, type RequestRow } from "../api";
import { DemoTag } from "../shared/DemoTag";
import { formatCost } from "../shared/formatMoney";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { LoadMore } from "../shared/LoadMore";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { formatTook, StatusPills } from "../shared/requestLooks";
import { SearchBox } from "../shared/SearchBox";
import { NoneRow, TableBox } from "../shared/TableBox";
import { TimeAgo } from "../shared/TimeAgo";
import { Unreachable } from "../shared/Unreachable";
import { useKept } from "../shared/useKept";
import { useList } from "../shared/useList";
import "./RequestsPage.css";

export default function RequestsPage() {
  const [search, setSearch] = useKept("requests search", "");
  const load = useCallback(() => getRequests(search), [search]);
  const { list: first, asking, firstPage, reload, loadMore } = useList(load);
  const list = first.state === "loaded" ? first.data : undefined;
  // While a newer search is asked, what's shown isn't its answer: nothing is said about it yet.
  const noneYet = !asking && !search && list?.requests.length === 0;

  const more = () =>
    loadMore(
      (shown) => getRequests(search, shown.requests[shown.requests.length - 1].request_id),
      (shown, next) => ({ ...next, requests: [...shown.requests, ...next.requests] })
    );

  return (
    <>
      {list?.price_list === "demo" && <DemoTag />}
      <PageHead title="Requests" description="Every request, including refused ones. Newest first." />
      {/* The search box stays whatever the list does, so that it keeps what's typed. */}
      <div className="card section requests">
        <div className="filters">
          <SearchBox
            label="Search requests"
            placeholder="Request ID, or words in a message"
            start={search}
            onSearch={setSearch}
          />
        </div>
        {list && !noneYet && (
          <Requests requests={list.requests} priceList={list.price_list} noMatch={!asking && !!search} />
        )}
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
          <th className="num">{priceList === "demo" ? "Cost (demo)" : "Cost"}</th>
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
