import { Button } from "@ui-sdk/react/button";
import { useState } from "react";
import { getRequests, type PriceList, type RequestList, type RequestRow } from "../api";
import { DemoTag } from "../shared/DemoTag";
import { formatCost } from "../shared/formatMoney";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { popUpRefusal } from "../shared/PopUp";
import { formatTook, StatusPills } from "../shared/requestLooks";
import { TableBox } from "../shared/TableBox";
import { TimeAgo } from "../shared/TimeAgo";
import { Unreachable } from "../shared/Unreachable";
import { useLoad } from "../shared/useLoad";
import "./RequestsPage.css";

export default function RequestsPage() {
  const [first, reload] = useLoad(getRequests);
  // The first page with what "Load more" has added to it. "more" is the last answer's.
  const [longer, setLonger] = useState<RequestList>();
  const list = longer ?? (first.state === "loaded" ? first.data : undefined);

  async function loadMore(shown: RequestList) {
    try {
      const next = await getRequests(shown.requests[shown.requests.length - 1].request_id);
      setLonger({ ...next, requests: [...shown.requests, ...next.requests] });
    } catch (refusal) {
      popUpRefusal(refusal);
    }
  }

  return (
    <>
      {list?.price_list === "demo" && <DemoTag top />}
      <PageHead title="Requests" description="Every request, including refused ones. Newest first." />
      {first.state === "loading" && <LoadingCards />}
      {first.state === "failed" && <Unreachable onTryAgain={reload} />}
      {list &&
        (list.requests.length === 0 ? (
          <div className="state-box">
            <h1>No requests yet</h1>
            <p>Every request an app sends, including refused ones, will be listed here.</p>
          </div>
        ) : (
          <div className="card section requests">
            <Requests requests={list.requests} priceList={list.price_list} />
            {list.more && (
              <div className="more">
                <Button onClick={() => loadMore(list)}>Load more</Button>
              </div>
            )}
          </div>
        ))}
    </>
  );
}

function Requests({ requests, priceList }: { requests: RequestRow[]; priceList: PriceList }) {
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
  if (real_cost === null) return "—";
  return priceList === "demo" ? `${formatCost(real_cost)} real` : formatCost(real_cost);
}
