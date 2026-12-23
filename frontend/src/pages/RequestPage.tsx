import { Button } from "@ui-sdk/react/button";
import { useCallback, type ReactNode } from "react";
import { Link, useParams } from "react-router";
import { getRequest, type Amounts, type RequestDetails, type RequestPart } from "../api";
import Icon from "../Icon";
import { COMPANY_LABELS } from "../shared/companies";
import { DemoTag } from "../shared/DemoTag";
import { formatCost } from "../shared/formatMoney";
import { formatAgo, formatFullTime } from "../shared/formatWhen";
import { LoadingCards } from "../shared/LoadingCards";
import PageHead from "../shared/PageHead";
import { popUp } from "../shared/PopUp";
import { formatTook, StatusPills } from "../shared/requestLooks";
import { TableBox } from "../shared/TableBox";
import { Unreachable } from "../shared/Unreachable";
import { useLoad } from "../shared/useLoad";
import "./RequestPage.css";

// Opened as /requests/survey-chat_20261223_101500_8f3k
export default function RequestPage() {
  const { requestId = "" } = useParams();
  const load = useCallback(() => getRequest(requestId), [requestId]);
  const [page, reload] = useLoad(load);

  // Any 404: an address like /requests/a%2Fb reaches no address of the gateway's, so it has no refusal of ours.
  if (page.state === "failed" && page.error.status === 404) {
    return (
      <div className="state-box">
        <h1>Request not found</h1>
        <p>Nothing here has that address.</p>
        <Link className="btn" to="/requests">
          Go to Requests
        </Link>
      </div>
    );
  }
  return (
    <div className="request-page">
      <PageHead title="Request" description="What was asked, what came back and what it cost." />
      {page.state === "loading" && <LoadingCards count={2} />}
      {page.state === "failed" && <Unreachable onTryAgain={reload} />}
      {page.state === "loaded" && <Details request={page.data} />}
    </div>
  );
}

function Details({ request }: { request: RequestDetails }) {
  return (
    <>
      {request.demo_cost !== null && <DemoTag top />}
      <Facts request={request} />
      <div className="columns">
        <div className="said">
          <div className="card">
            <div className="card-h">
              <h2>Prompt</h2>
            </div>
            <Prompt request={request} />
          </div>
          <div className="card">
            <div className="card-h">
              <h2>Reply</h2>
            </div>
            <div className="card-b">
              <div className="codebox">
                {request.reply ?? <span className="faint">No reply: {request.reason ?? "still running"}</span>}
              </div>
            </div>
          </div>
        </div>
        <TokensAndCost request={request} />
      </div>
    </>
  );
}

function Facts({ request }: { request: RequestDetails }) {
  const { request_id: id, app, status, demo_cost, real_cost, parts } = request;
  const [answeredBy, model] = whoAnswered(request);

  async function copy() {
    try {
      await navigator.clipboard.writeText(id); // there's no clipboard at all on a page that isn't secure
    } catch {
      popUp("Couldn't copy. Select the ID and copy it yourself.");
      return;
    }
    popUp("Copied");
  }

  let cost = real_cost === null ? "—" : formatCost(real_cost);
  let costNote: string | undefined;
  if (demo_cost !== null) {
    cost = formatCost(demo_cost);
    costNote = real_cost === null ? undefined : `real ${formatCost(real_cost)}`;
  } else if (status === "started") {
    costNote = "not known yet";
  } else if (!parts.length) {
    costNote = "nothing charged";
  } else if (real_cost === null) {
    costNote = "not known";
  }

  return (
    <div className="card section facts">
      <Fact label="Request ID">
        <span className="rid">{id}</span>
        <Button className="copy" aria-label="Copy request ID" title="Copy ID" onClick={copy}>
          <Icon>
            <rect width="14" height="14" x="8" y="8" rx="2" />
            <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
          </Icon>
        </Button>
      </Fact>
      <Fact label="App">
        {app ? app.name : <span className="faint">unknown key</span>}
        {app?.deleted && <span className="pill">deleted</span>}
      </Fact>
      <Fact label="Key" note={request.key_cancelled ? "cancelled" : undefined}>
        {request.key_start ?? (app ? "—" : "Not recognised")}
      </Fact>
      <Fact label="Time" note={formatAgo(request.sent_at)}>
        {formatFullTime(request.sent_at)}
      </Fact>
      <Fact label="Status">
        <StatusPills status={status} backup={request.backup} />
      </Fact>
      <Fact label="Answered by" note={model}>
        {answeredBy}
      </Fact>
      <Fact label="Took" note={status === "started" ? "still running" : undefined}>
        {formatTook(request.took_ms)}
      </Fact>
      <Fact label={demo_cost === null ? "Cost" : "Cost (demo)"} note={costNote}>
        {cost}
      </Fact>
      <Reasons request={request} />
    </div>
  );
}

function Fact({ label, note, children }: { label: string; note?: string | null; children: ReactNode }) {
  return (
    <div>
      <div className="l">{label}</div>
      <div className="v">{children}</div>
      {note && <div className="s">{note}</div>}
    </div>
  );
}

/** The company and, under it, the model that answered. */
function whoAnswered({ parts, status }: RequestDetails): [string, string?] {
  const last = parts[parts.length - 1];
  if (!last) return ["No company", "stopped before one was called"];
  if (status === "failed") {
    const tried = [...new Set(parts.map((part) => COMPANY_LABELS[part.company]))];
    return ["Nobody", `${tried.join(" and ")} ${tried.length > 1 ? "were" : "was"} tried`];
  }
  const company = COMPANY_LABELS[last.company];
  return [status === "started" ? `Waiting for ${company}` : company, last.model ?? undefined];
}

// Why it was refused or failed, and why the backup was used.
function Reasons({ request }: { request: RequestDetails }) {
  const { status, reason, backup, backup_reason, parts } = request;
  const info = <path d="M12 16v-4M12 8h.01M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0" />;
  const alert = <path d="m21.7 18-8-14a2 2 0 0 0-3.4 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3M12 9v4M12 17h.01" />;
  const last = parts[parts.length - 1];

  return (
    <>
      {(status === "refused" || status === "failed") && (
        <div className={status === "refused" ? "reason warn" : "reason bad"}>
          <Icon>{alert}</Icon>
          <b>
            {status === "refused" ? "Refused" : "Failed"}: {reason}.
          </b>
        </div>
      )}
      {backup && last && (
        <div className="reason">
          <Icon>{info}</Icon>
          <span>
            <b>{status === "done" ? "Answered by the backup." : "Sent to the backup."}</b>{" "}
            {backup_reason ? `${backup_reason}, so the` : "The"} request went to {COMPANY_LABELS[last.company]}.
          </span>
        </div>
      )}
    </>
  );
}

// Each message with its role. A prompt that isn't messages is shown as it was sent. All of it as text.
function Prompt({ request }: { request: RequestDetails }) {
  return (
    <div className="card-b messages">
      {request.messages ? (
        request.messages.map((message, index) => (
          <div key={index}>
            <span className="role">{message.role}</span>
            <div className="codebox">{message.content}</div>
          </div>
        ))
      ) : (
        <div className="codebox">{request.prompt || <span className="faint">Nothing was sent</span>}</div>
      )}
    </div>
  );
}

function TokensAndCost({ request }: { request: RequestDetails }) {
  // Demo costs only exist for a request made while demo prices were in use.
  const demo = request.demo_cost !== null;
  const columns = demo ? 4 : 3;

  return (
    <div className="card tokens">
      <div className="card-h">
        <h2>Tokens and cost</h2>
      </div>
      <TableBox>
        <thead>
          <tr>
            <th />
            <th className="num">Tokens</th>
            {demo && <th className="num">Demo</th>}
            <th className="num">Real</th>
          </tr>
        </thead>
        <tbody>
          {!request.parts.length && (
            <tr>
              <td className="muted part" colSpan={columns}>
                No tokens used: the request stopped before reaching an AI company.
              </td>
            </tr>
          )}
          {request.parts.map((part, index) => (
            <Part key={index} part={part} demo={demo} columns={columns} />
          ))}
        </tbody>
      </TableBox>
    </div>
  );
}

// One try at a company: what happened, then its tokens and costs if it used any.
function Part({ part, demo, columns }: { part: RequestPart; demo: boolean; columns: number }) {
  const lines: [string, Amounts][] = [
    ["Input", part.input],
    ["Output", part.output],
    ["Total", part.total],
  ];
  return (
    <>
      <tr className={part.total.tokens ? "head" : undefined}>
        <td className="part" colSpan={columns}>
          <b>
            {COMPANY_LABELS[part.company]}
            {part.model && ` · ${part.model}`}
          </b>
          <span className="faint">{whatHappened(part)}</span>
        </td>
      </tr>
      {!!part.total.tokens &&
        lines.map(([label, amounts]) => (
          <tr key={label} className={label === "Total" ? "total" : undefined}>
            <td>{label}</td>
            <td className="num">{amounts.tokens?.toLocaleString("en")}</td>
            {demo && <td className="num">{amounts.demo === null ? "—" : formatCost(amounts.demo)}</td>}
            <td className="num muted">{amounts.real === null ? "—" : formatCost(amounts.real)}</td>
          </tr>
        ))}
    </>
  );
}

function whatHappened({ running, error, total }: RequestPart) {
  if (running) return "still running, cost not known yet";
  const ending = error ?? "reply complete";
  if (total.tokens === null) return `${ending}: tokens and cost not known`;
  return total.tokens ? ending : `${ending}: no tokens, nothing charged`;
}
