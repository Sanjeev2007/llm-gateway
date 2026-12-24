import { useCallback, useRef, useState } from "react";
import { getApps, searchKeys, type AppRow, type KeyMatches, type Me } from "../api";
import { DemoTag } from "../shared/DemoTag";
import { formatMoney } from "../shared/formatMoney";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { LoadMore } from "../shared/LoadMore";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { popUpRefusal } from "../shared/PopUp";
import { SearchBox } from "../shared/SearchBox";
import { TableBox } from "../shared/TableBox";
import { TimeAgo } from "../shared/TimeAgo";
import { Unreachable } from "../shared/Unreachable";
import { useList } from "../shared/useList";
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
  const [search, setSearch] = useState("");
  const load = useCallback(() => getApps(search), [search]);
  const { list: page, asking, firstPage, reload, loadMore } = useList(load);
  const { found, dropFound, findKeys } = useKeySearch(isAdmin);
  const loaded = page.state === "loaded" ? page.data : undefined;

  // The apps a key was found in come first, then those found by name or developer, each app once. While a newer
  // search is asked, the loaded rows aren't its answer, so they aren't put behind a key's apps.
  const stale = asking && found.apps.length > 0;
  const byName = stale ? [] : (loaded?.apps ?? []);
  const apps = [...found.apps, ...byName.filter((app) => !found.apps.some((byKey) => byKey.id === app.id))];

  // With a key's apps among them, how many there are in all is only known once every other app is loaded.
  let count = "";
  if (loaded && !(found.apps.length && (asking || loaded.more))) {
    const total = found.apps.length ? apps.length : loaded.total;
    const all = total === 1 ? "1 app" : `${total.toLocaleString("en-US")} apps`;
    count = apps.length < total ? `${apps.length} of ${all}` : all;
  }

  const more = () =>
    loadMore(
      async (shown) => {
        const last = shown.apps[shown.apps.length - 1];
        const next = await getApps(search, last.id);
        // Deleted apps come last. If the last app shown was deleted meanwhile, the gateway went on from there, past
        // every app that isn't deleted: then the list goes on from the app before it.
        const mayHaveSkipped = last.status !== "deleted" && (next.apps[0]?.status ?? "deleted") === "deleted";
        return mayHaveSkipped ? getApps(search, shown.apps[shown.apps.length - 2].id) : next;
      },
      (shown, next) => {
        // An app that was renamed meanwhile can come again. It moves down, so that none shows twice.
        const again = new Set(next.apps.map((app) => app.id));
        return { ...next, apps: [...shown.apps.filter((app) => !again.has(app.id)), ...next.apps] };
      }
    );

  // No apps at all, which isn't the same as a search that finds none.
  const noApps = loaded && !search && !asking && !apps.length;

  return (
    <>
      <PageHead
        title={<>Apps {!noApps && count && <span className="count">{count}</span>}</>}
        description="Apps that call the AI through the gateway. Each has one gateway key."
      >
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
              placeholder={isAdmin ? "App name, developer, or any part of a key" : "App name or developer"}
              onSearch={setSearch}
              onType={dropFound}
              onEnter={findKeys}
            />
          </div>
          {loaded && <Apps apps={apps} matches={found.matches} none={!asking} />}
          {loaded?.more && !stale && <LoadMore firstPage={firstPage} onPress={more} />}
        </div>
      )}
      {page.state === "loading" && <LoadingCards />}
      {page.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
    </>
  );
}

const NO_KEYS: KeyMatches = { matches: [], apps: [] };

// Whose keys hold what's typed. Only for admins, and only on Enter: each match is saved as a look in the audit.
function useKeySearch(isAdmin: boolean) {
  const [found, setFound] = useState(NO_KEYS);
  // The text whose keys were asked for, until something else is typed.
  const asked = useRef("");
  // Numbered, so that a late answer to an older search is dropped, also one for the same text.
  const newest = useRef(0);

  // What was found belongs to the text as it was.
  function dropFound() {
    setFound(NO_KEYS);
    asked.current = "";
    newest.current += 1;
  }

  // Once per text.
  async function findKeys(typed: string) {
    if (!isAdmin || !typed.trim() || asked.current === typed) {
      return;
    }
    asked.current = typed;
    const mine = ++newest.current;
    try {
      const answer = await searchKeys(typed);
      if (mine === newest.current) {
        setFound(answer);
      }
    } catch (refusal) {
      if (mine === newest.current) {
        asked.current = ""; // so that Enter tries again
        popUpRefusal(refusal);
      }
    }
  }

  return { found, dropFound, findKeys };
}

// `none`: an empty list says that nothing matches. Not while the answer is still awaited.
function Apps({ apps, matches, none }: { apps: AppRow[]; matches: KeyMatches["matches"]; none: boolean }) {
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
          <tr>
            <td colSpan={7} className="muted none">
              No apps match
            </td>
          </tr>
        )}
      </tbody>
    </TableBox>
  );
}

// The line under an app's name.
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

  return (
    <LinkRow
      to={`/apps/${app.id}`}
      className={app.status === "deleted" ? "faint" : undefined}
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
