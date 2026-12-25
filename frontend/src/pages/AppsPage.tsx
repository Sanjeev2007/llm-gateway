import { useCallback, useRef, useState } from "react";
import { appChangeCount, getApps, searchKeys, type AppRow, type KeyMatches, type Me } from "../api";
import { DemoTag } from "../shared/DemoTag";
import { foundBy } from "../shared/foundBy";
import { formatCount } from "../shared/formatCount";
import { formatMoney } from "../shared/formatMoney";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { LoadMore } from "../shared/LoadMore";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { popUpRefusal } from "../shared/PopUp";
import { SearchBox } from "../shared/SearchBox";
import { NoneRow, TableBox } from "../shared/TableBox";
import { TimeAgo } from "../shared/TimeAgo";
import { Unreachable } from "../shared/Unreachable";
import { useKept } from "../shared/useKept";
import { useList } from "../shared/useList";
import { useOnScreen } from "../shared/useOnScreen";
import NewAppForm from "./NewAppForm";
import { NoApps } from "./NoApps";
import "./AppsPage.css";

const STATUSES: Record<AppRow["status"], { word: string; tone: string }> = {
  active: { word: "Active", tone: "ok" },
  unused: { word: "Unused 3 months", tone: "warn" },
  deleted: { word: "Deleted", tone: "" },
};

export default function AppsPage({ role }: { role: Me["role"] }) {
  const isAdmin = role === "admin";
  const [search, setSearch] = useKept("apps search", "");
  const load = useCallback(() => getApps(search), [search]);
  const { list: page, asking, firstPage, reload, loadMore } = useList(load);
  const { found, asked, dropFound, findKeys } = useKeySearch(isAdmin);
  const loaded = page.state === "loaded" ? page.data : undefined;

  // The apps a key was found in come first, then those found by name or developer, each app once. While a newer
  // search is asked, the loaded rows aren't its answer, so they aren't put behind a key's apps.
  const stale = asking && found.apps.length > 0;
  const byName = stale ? [] : (loaded?.apps ?? []);
  // A key's app shows as the list has it, if it's in there: that row was loaded later.
  const apps = [
    ...found.apps.map((byKey) => byName.find((app) => app.id === byKey.id) ?? byKey),
    ...byName.filter((app) => !found.apps.some((byKey) => byKey.id === app.id)),
  ];

  const more = () =>
    loadMore(
      (shown) => getApps(search, shown.apps[shown.apps.length - 1].id),
      (shown, next) => {
        // An app that was renamed or deleted meanwhile can come again. It moves down, so that none shows twice.
        const again = new Set(next.apps.map((app) => app.id));
        return { ...next, apps: [...shown.apps.filter((app) => !again.has(app.id)), ...next.apps] };
      }
    );

  // No apps at all, which isn't the same as a search that finds none.
  const noApps = loaded && !search && !asking && !apps.length;

  return (
    <>
      <PageHead title="Apps" description="Apps that call the AI through the gateway. Each has one gateway key.">
        {isAdmin && <NewAppForm />}
      </PageHead>
      {noApps ? (
        <NoApps isAdmin={isAdmin} />
      ) : (
        // The box keeps what's typed, so it stays while the list is loading, empty or can't be loaded.
        <div className="card section apps">
          {loaded?.price_list === "demo" && <DemoTag />}
          <div className="filters">
            <SearchBox
              label="Search apps"
              placeholder={isAdmin ? "Name, developer, key, or status:unused" : "Name, developer, or status:unused"}
              start={search}
              onSearch={setSearch}
              onType={dropFound}
              onEnter={findKeys}
            />
          </div>
          {loaded && (
            <Apps apps={apps} matches={found.matches} none={!asking} enterHint={isAdmin && !asked} />
          )}
          {loaded?.more && !stale && <LoadMore firstPage={firstPage} onPress={more} />}
        </div>
      )}
      {page.state === "loading" && <LoadingCards />}
      {page.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
    </>
  );
}

const NO_KEYS: KeyMatches = { matches: [], apps: [] };
// What a key search found, the text it was asked for, and how many changes to apps had gone through by then.
const NOT_ASKED = { part: "", found: NO_KEYS, changes: 0 };

// Whose keys hold what's typed. Only for admins, and only on Enter: each match is saved as a look in the audit.
function useKeySearch(isAdmin: boolean) {
  // Kept with the search, so that coming back to the page doesn't ask again: that would be another look.
  const [kept, keep] = useKept("apps key search", NOT_ASKED);
  // Dropped after a change to an app, or a row could show it as it was. Only Enter asks again.
  const current = kept.changes === appChangeCount() ? kept : NOT_ASKED;
  // The text whose keys were asked for, until something else is typed.
  const [asked, setAsked] = useState(current.part);
  // Numbered, so that a late answer to an older search is dropped, also one for the same text.
  const newest = useRef(0);
  const onScreen = useOnScreen();

  // What was found belongs to the text as it was.
  function dropFound() {
    keep(NOT_ASKED);
    setAsked("");
    newest.current += 1;
  }

  // Once per text.
  async function findKeys(typed: string) {
    // "key:8f3k" asks for 8f3k, as the part alone does.
    const part = typed.trim().replace(/^key:\s*/i, "");
    if (!isAdmin || !part || asked === part) {
      return;
    }
    setAsked(part);
    const changes = appChangeCount();
    const mine = ++newest.current;
    // Also dropped once the page was left, or it could be kept beside what's searched by then.
    const wanted = () => mine === newest.current && onScreen.current;
    try {
      const found = await searchKeys(part);
      if (wanted()) {
        keep({ part, found, changes });
      }
    } catch (refusal) {
      if (wanted()) {
        setAsked(""); // so that Enter tries again
        popUpRefusal(refusal);
      }
    }
  }

  // A viewer, who may have been an admin when it was found, sees none of it.
  return { found: isAdmin ? current.found : NO_KEYS, asked, dropFound, findKeys };
}

interface AppsProps {
  apps: AppRow[];
  matches: KeyMatches["matches"];
  none: boolean; // an empty list says that nothing matches. Not while the answer is still awaited.
  enterHint: boolean; // and that Enter would search the keys, which nothing else on the page says
}

function Apps({ apps, matches, none, enterHint }: AppsProps) {
  return (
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
        {apps.map((app) => (
          <Row key={app.id} app={app} matches={matches.filter((match) => match.app_id === app.id)} />
        ))}
        {none && !apps.length && (
          <NoneRow columns={7}>{enterHint ? "No apps match. Press Enter to search the keys." : "No apps match"}</NoneRow>
        )}
      </tbody>
    </TableBox>
  );
}

// What the quieter line of an app's name says of its key.
function keyLine({ key_state, key_start }: AppRow) {
  if (key_state === "none") return "no key yet";
  if (key_state === "cancelled") return "key cancelled";
  return key_start ?? "—"; // a working key that can't be unlocked
}

// Several keys of one app can match: its working one, and cancelled ones.
function KeyMarks({ matches }: Pick<KeyMatches, "matches">) {
  return (
    <>
      {matches.some((match) => !match.cancelled) && <span className="pill ok">Key match</span>}
      {matches.some((match) => match.cancelled) && <span className="pill">Key match, cancelled</span>}
    </>
  );
}

function Row({ app, matches }: { app: AppRow } & Pick<KeyMatches, "matches">) {
  const status = STATUSES[app.status];
  const developers = foundBy(app.found_by_developers);

  return (
    <LinkRow
      to={`/apps/${app.id}`}
      className={app.status === "deleted" ? "faint" : undefined}
      // A long name is cut, so the whole of it shows on hover.
      first={
        <div title={app.name}>
          <NameCell
            name={app.name}
            // A long one is cut, so the whole of it shows on hover.
            detail={developers ? <span title={developers}>{`${developers} · ${keyLine(app)}`}</span> : keyLine(app)}
            mark={matches.length > 0 && <KeyMarks matches={matches} />}
          />
        </div>
      }
    >
      <td>
        <span className={`pill ${status.tone}`}>{status.word}</span>
      </td>
      <td className="num">{app.developers}</td>
      <td className="num">{formatCount(app.requests_7d)}</td>
      <td className="num">{formatMoney(app.spent)}</td>
      <td className="muted">
        <TimeAgo iso={app.last_used} />
      </td>
    </LinkRow>
  );
}
