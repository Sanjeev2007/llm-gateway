import { Input } from "@ui-sdk/react/input";
import { useState } from "react";
import { getApps, type AppList, type AppRow, type Me } from "../api";
import Icon from "../Icon";
import { DemoTag } from "../shared/DemoTag";
import { formatMoney } from "../shared/formatMoney";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { TableBox } from "../shared/TableBox";
import { TimeAgo } from "../shared/TimeAgo";
import { Unreachable } from "../shared/Unreachable";
import { useLoad } from "../shared/useLoad";
import NewAppForm from "./NewAppForm";
import "./AppsPage.css";

const STATUSES: Record<AppRow["status"], { word: string; tone: string }> = {
  active: { word: "active", tone: "ok" },
  unused: { word: "unused 3 months", tone: "warn" },
  deleted: { word: "deleted", tone: "" },
};

export default function AppsPage({ role }: { role: Me["role"] }) {
  const [page, reload] = useLoad(getApps);
  const isAdmin = role === "admin";

  return (
    <>
      <PageHead title="Apps" description="Apps that call the AI through the gateway. Each has one gateway key.">
        {isAdmin && <NewAppForm />}
      </PageHead>
      {page.state === "loading" && <LoadingCards />}
      {page.state === "failed" && <Unreachable onTryAgain={reload} />}
      {page.state === "loaded" && <Apps {...page.data} isAdmin={isAdmin} />}
    </>
  );
}

function Apps({ apps, price_list, isAdmin }: AppList & { isAdmin: boolean }) {
  const [search, setSearch] = useState("");
  const found = apps.filter((app) => app.name.toLowerCase().includes(search.toLowerCase()));

  if (!apps.length) {
    return (
      <div className="state-box">
        <h1>No apps yet</h1>
        <p>Add an app to give it a key, limits and a budget.</p>
        {isAdmin && <NewAppForm />}
      </div>
    );
  }
  return (
    <div className="card apps">
      {price_list === "demo" && <DemoTag top />}
      <div className="search">
        <Icon>
          <circle cx="11" cy="11" r="8" />
          <path d="m21 21-4.3-4.3" />
        </Icon>
        <Input
          aria-label="Search apps"
          placeholder={isAdmin ? "Search apps by name, or any part of a key" : "Search apps by name"}
          value={search}
          onChange={(event) => setSearch(event.currentTarget.value)}
        />
      </div>
      <TableBox>
        <thead>
          <tr>
            <th>App</th>
            <th>Status</th>
            <th className="num">Developers</th>
            <th className="num">Requests (7 d)</th>
            <th className="num">Spent this month</th>
            <th>Last used</th>
            <th className="go" />
          </tr>
        </thead>
        <tbody>
          {found.map((app) => (
            <Row key={app.id} app={app} />
          ))}
          {!found.length && (
            <tr>
              <td colSpan={7} className="muted none">
                No apps match
              </td>
            </tr>
          )}
        </tbody>
      </TableBox>
    </div>
  );
}

// The line under an app's name.
function keyLine({ key_state, key_start }: AppRow) {
  if (key_state === "none") return "no key yet";
  if (key_state === "cancelled") return "key cancelled";
  return key_start ?? "—"; // a working key that can't be unlocked
}

function Row({ app }: { app: AppRow }) {
  const status = STATUSES[app.status];

  return (
    <LinkRow
      to={`/apps/${app.id}`}
      className={app.status === "deleted" ? "deleted" : undefined}
      // A long name is cut, so the whole of it shows on hover.
      first={
        <div title={app.name}>
          <NameCell name={app.name} detail={keyLine(app)} />
        </div>
      }
    >
      <td>
        <span className={`pill ${status.tone}`}>{status.word}</span>
      </td>
      <td className="num">{app.developers}</td>
      <td className="num">{app.requests_7d.toLocaleString("en-US")}</td>
      <td className="num">{formatMoney(app.spent)}</td>
      <td className="muted">
        <TimeAgo iso={app.last_used} />
      </td>
    </LinkRow>
  );
}
