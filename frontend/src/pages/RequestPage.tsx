import { Button } from "@ui-sdk/react/button";
import { useCallback, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router";
import {
  getRequest,
  showRequestKey,
  type Amounts,
  type FailureKind,
  type Me,
  type RequestDetails,
  type RequestPart,
} from "../api";
import Icon, { COPY_SHAPE } from "../Icon";
import { DemoTag } from "../shared/DemoTag";
import { formatCount } from "../shared/formatCount";
import { formatCost } from "../shared/formatMoney";
import { formatAgo, formatFullTime } from "../shared/formatWhen";
import { LoadingCards } from "../shared/LoadingCards";
import { NotFound } from "../shared/NotFound";
import PageHead from "../shared/PageHead";
import { popUp } from "../shared/PopUp";
import { PROVIDER_LABELS } from "../shared/providers";
import { formatTook, StatusPills } from "../shared/requestLooks";
import { TableBox } from "../shared/TableBox";
import { Unreachable } from "../shared/Unreachable";
import { useAct, type Act } from "../shared/useAct";
import { useLoad } from "../shared/useLoad";
import "./RequestPage.css";
import { RequestSteps } from "./RequestSteps";

// Opened as /requests/survey-chat_20261223_101500_8f3k
export default function RequestPage({ role }: { role: Me["role"] }) {
  const { requestId = "" } = useParams();
  const load = useCallback(() => getRequest(requestId), [requestId]);
  const [page, reload] = useLoad(load);
  const act = useAct(() => {}, reload); // a look at the key changes nothing here

  // Any 404: an address like /requests/a%2Fb reaches no address of the gateway's, so it has no refusal of ours.
  if (page.state === "failed" && page.error.status === 404) {
    return <NotFound what="Request" to="/requests" list="Requests" />;
  }
  return (
    <div className="request-page">
      {page.state === "loading" && (
        <>
          <PageHead title="Request" description="What was asked, what came back and what it cost." />
          <LoadingCards count={2} />
        </>
      )}
      {page.state === "failed" && <Unreachable onTryAgain={reload} />}
      {page.state === "loaded" && <Details request={page.data} isAdmin={role === "admin"} act={act} />}
    </div>
  );
}

interface DetailsProps {
  request: RequestDetails;
  isAdmin: boolean;
  act: Act;
}

function Details({ request, isAdmin, act }: DetailsProps) {
  return (
    <>
      <PageHead inner title={request.request_id} />
      {request.demo_cost !== null && <DemoTag />}
      <Facts request={request} isAdmin={isAdmin} act={act} />
      <RequestSteps request={request} />
      <div className="two-col">
        <div className="card section">
          <div className="card-h">
            <h2>Prompt</h2>
          </div>
          <Prompt request={request} />
        </div>
        <div>
          <div className="card section">
            <div className="card-h">
              <h2>Reply</h2>
            </div>
            <div className="card-b">
              <div className="codebox reply">
                {request.reply ?? <span className="faint">No reply: {request.reason ?? "still running"}</span>}
              </div>
            </div>
          </div>
          <TokensAndCost request={request} />
        </div>
      </div>
    </>
  );
}

function Facts({ request, isAdmin, act }: DetailsProps) {
  const { request_id: id, app, status, demo_cost, real_cost, parts } = request;
  const [answeredBy, model] = whoAnswered(request);
  const last = parts[parts.length - 1];

  async function copy() {
    try {
      await navigator.clipboard.writeText(id); // there's no clipboard at all on a page that isn't secure
    } catch {
      popUp("Couldn't copy. Select the ID and copy it yourself.");
      return;
    }
    popUp("Copied");
  }

  let cost = formatCost(real_cost);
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
        <Button className="small" aria-label="Copy request ID" title="Copy ID" onClick={copy}>
          <Icon>{COPY_SHAPE}</Icon>
        </Button>
      </Fact>
      <Fact label="App">
        {app ? (
          <PageLink to={`/apps/${app.id}`}>{app.name}</PageLink>
        ) : (
          <span className="faint">unknown key</span>
        )}
        {app?.deleted && <span className="pill bad">Deleted</span>}
      </Fact>
      <Key request={request} isAdmin={isAdmin} act={act} />
      <Fact label="Time" note={formatAgo(request.sent_at)}>
        {formatFullTime(request.sent_at)}
      </Fact>
      <Fact label="Status">
        <StatusPills status={status} backup={request.backup} />
      </Fact>
      <Fact label="Answered by" note={model}>
        {/* To all of the provider, not only its model. */}
        {status === "done" && last ? (
          <PageLink to={`/usage?provider=${last.provider}`}>{answeredBy}</PageLink>
        ) : (
          answeredBy
        )}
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

/** The key it was sent with: its start, or all of it while an admin looks. An unknown key was never saved. */
function Key({ request: { request_id, app, key_start, key_cancelled }, isAdmin, act }: DetailsProps) {
  const [full, setFull] = useState<string>();

  const show = () =>
    act(async () => setFull((await showRequestKey(request_id)).key), "Key shown · this look is saved in the audit");

  return (
    <Fact label="Key" note={key_cancelled ? "cancelled" : undefined}>
      <span>{full ?? key_start ?? (app ? "—" : "Not recognised")}</span>
      {isAdmin && app && (
        <Button className="small" onClick={full ? () => setFull(undefined) : show}>
          {full ? "Hide key" : "Show key"}
        </Button>
      )}
    </Fact>
  );
}

/** A fact's value that opens the page it's about. */
function PageLink({ to, children }: { to: string; children: string }) {
  return (
    <Link className="to-page" to={to}>
      <span>{children}</span>
      <Icon>
        <path d="M7 17 17 7M8 7h9v9" />
      </Icon>
    </Link>
  );
}

/** The provider and, under it, the model that answered. A request that named no model says so there. */
function whoAnswered({ parts, status, default_model }: RequestDetails): [string, string?] {
  const byDefault = default_model ? `default · ${default_model}` : undefined;
  // What happened when nobody answered, after the default if the request got it.
  const nobody = (what: string) => (byDefault ? `${byDefault} · ${what}` : what);
  const last = parts[parts.length - 1];
  if (!last) return ["No provider", nobody("stopped before one was called")];
  if (status === "failed") {
    const tried = [...new Set(parts.map((part) => PROVIDER_LABELS[part.provider]))];
    return ["Nobody", nobody(`${tried.join(" and ")} ${tried.length > 1 ? "were" : "was"} tried`)];
  }
  const provider = PROVIDER_LABELS[last.provider];
  return [status === "started" ? `Waiting for ${provider}` : provider, byDefault ?? last.model ?? undefined];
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
            {backup_reason ? `${backup_reason}, so the` : "The"} request went to {PROVIDER_LABELS[last.provider]}.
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
                No tokens used: the request stopped before reaching a provider.
              </td>
            </tr>
          )}
          {request.parts.map((part, index) => (
            <Part key={index} part={part} next={request.parts[index + 1]} demo={demo} columns={columns} />
          ))}
        </tbody>
      </TableBox>
    </div>
  );
}

interface PartProps {
  part: RequestPart;
  next?: RequestPart; // the try after it
  demo: boolean;
  columns: number;
}

// One try at a provider: what happened and what came next, then its tokens and costs if it used any.
function Part({ part, next, demo, columns }: PartProps) {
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
            {PROVIDER_LABELS[part.provider]}
            {part.model && ` · ${part.model}`}
          </b>
          <span className="faint">{whatHappened(part)}</span>
          {next && (
            <span>
              {PROVIDER_LABELS[part.provider]} failed, tried{" "}
              {next.provider === part.provider ? "it again" : PROVIDER_LABELS[next.provider]}
            </span>
          )}
        </td>
      </tr>
      {!!part.total.tokens &&
        lines.map(([label, amounts]) => (
          <tr key={label} className={label === "Total" ? "total" : undefined}>
            <td>{label}</td>
            <td className="num">{amounts.tokens !== null && formatCount(amounts.tokens)}</td>
            {demo && <td className="num">{formatCost(amounts.demo)}</td>}
            <td className="num muted">{formatCost(amounts.real)}</td>
          </tr>
        ))}
    </>
  );
}

const KIND_WORDS: Record<FailureKind, string> = {
  hiccup: "Small hiccup",
  too_fast: "Too many requests",
  out_of_money: "Out of money",
  written_wrong: "Written wrong",
  silent: "Gone silent",
  key_refused: "Our key was refused",
};

function whatHappened({ running, failure_kind, error, total }: RequestPart) {
  if (running) return "still running, cost not known yet";
  const kind = failure_kind ? `${KIND_WORDS[failure_kind]} · ` : "";
  const ending = kind + (error ?? "reply complete");
  if (total.tokens === null) return `${ending}: tokens and cost not known`;
  return total.tokens ? ending : `${ending}: no tokens, nothing charged`;
}
