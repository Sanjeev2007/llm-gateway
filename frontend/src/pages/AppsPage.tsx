import { Input } from "@ui-sdk/react/input";
import { useRef, useState } from "react";
import { getApps, searchKeys, type AppList, type AppRow, type KeyMatches, type Me } from "../api";
import Icon from "../Icon";
import { DemoTag } from "../shared/DemoTag";
import { formatMoney } from "../shared/formatMoney";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { popUpRefusal } from "../shared/PopUp";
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
  const keySearch = useKeySearch(isAdmin, reload);

  return (
    <>
      <PageHead title="Apps" description="Apps that call the AI through the gateway. Each has one gateway key.">
        {isAdmin && <NewAppForm />}
      </PageHead>
      {page.state === "loading" && <LoadingCards />}
      {page.state === "failed" && <Unreachable onTryAgain={reload} />}
      {page.state === "loaded" && <Apps {...page.data} isAdmin={isAdmin} keySearch={keySearch} />}
    </>
  );
}

// What is typed in the search box, and whose keys matched it. Held above the list, so that both outlive a
// reload of the list that fails.
function useKeySearch(isAdmin: boolean, reload: () => void) {
  const [search, setSearch] = useState("");
  const [matches, setMatches] = useState<KeyMatches["matches"]>([]);
  // The text whose keys were asked for, until something else is typed.
  const asked = useRef("");
  // Numbered, so that a late answer to an older search is dropped, also one for the same text.
  const newest = useRef(0);

  function changeSearch(typed: string) {
    setSearch(typed);
    setMatches([]);
    asked.current = "";
    newest.current += 1;
  }

  // Only on Enter, and once per text: each match is saved as a look in the audit.
  async function findKeys(apps: AppRow[]) {
    if (!isAdmin || !search.trim() || asked.current === search) {
      return;
    }
    asked.current = search;
    const mine = ++newest.current;
    try {
      const answer = await searchKeys(search);
      if (mine !== newest.current) {
        return; // something else was typed meanwhile
      }
      setMatches(answer.matches);
      // The key of an app that was added after this page was opened.
      if (answer.matches.some((match) => !apps.some((app) => app.id === match.app_id))) {
        reload();
      }
    } catch (refusal) {
      if (mine === newest.current) {
        asked.current = ""; // so that Enter tries again
        popUpRefusal(refusal);
      }
    }
  }

  return { search, matches, changeSearch, findKeys };
}

type AppsProps = AppList & { isAdmin: boolean; keySearch: ReturnType<typeof useKeySearch> };

function Apps({ apps, price_list, isAdmin, keySearch }: AppsProps) {
  const { search, matches, changeSearch, findKeys } = keySearch;
  const matchesOf = (app: AppRow) => matches.filter((match) => match.app_id === app.id);
  const found = apps.filter(
    (app) => app.name.toLowerCase().includes(search.toLowerCase()) || matchesOf(app).length > 0
  );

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
      <form
        className="search"
        onSubmit={(event) => {
          event.preventDefault();
          findKeys(apps);
        }}
      >
        <Icon>
          <circle cx="11" cy="11" r="8" />
          <path d="m21 21-4.3-4.3" />
        </Icon>
        <Input
          aria-label="Search apps"
          placeholder={isAdmin ? "Search apps by name, or any part of a key" : "Search apps by name"}
          value={search}
          // It may be a part of a key, which the browser mustn't keep or send to a spelling service.
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => changeSearch(event.currentTarget.value)}
        />
      </form>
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
            <Row key={app.id} app={app} matches={matchesOf(app)} />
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

// Several keys of one app can match: its working one, and cancelled ones.
function KeyMarks({ matches }: KeyMatches) {
  return (
    <>
      {matches.some((match) => !match.cancelled) && <span className="pill ok">key match</span>}
      {matches.some((match) => match.cancelled) && <span className="pill">key match, cancelled</span>}
    </>
  );
}

function Row({ app, matches }: { app: AppRow } & KeyMatches) {
  const status = STATUSES[app.status];

  return (
    <LinkRow
      to={`/apps/${app.id}`}
      className={app.status === "deleted" ? "deleted" : undefined}
      // A long name is cut, so the whole of it shows on hover.
      first={
        <div title={app.name}>
          <NameCell name={app.name} detail={keyLine(app)} mark={matches.length > 0 && <KeyMarks matches={matches} />} />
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
