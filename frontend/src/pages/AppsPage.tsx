import { Button } from "@ui-sdk/react/button";
import { useCallback, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";
import {
  appChangeCount,
  getApps,
  otherAppsQuery,
  searchKeys,
  type AppOrder,
  type AppRow,
  type KeyMatches,
  type MapView,
  type Me,
} from "../api";
import Icon from "../Icon";
import { appIdOf } from "../shared/appIdOf";
import { DemoTag } from "../shared/DemoTag";
import { foundBy } from "../shared/foundBy";
import { counted, formatCount } from "../shared/formatCount";
import { formatMoney } from "../shared/formatMoney";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { LoadMore } from "../shared/LoadMore";
import { mapOf, MEASURES, measureOf } from "../shared/measures";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { periodWords } from "../shared/periodWords";
import { popUpRefusal } from "../shared/PopUp";
import { providerOf } from "../shared/ProviderPicker";
import { SearchBox } from "../shared/SearchBox";
import { APP_AND_KEY_FIELDS, APP_FIELDS } from "../shared/searchFields";
import { NoneRow, TableBox } from "../shared/TableBox";
import { TimeAgo } from "../shared/TimeAgo";
import { timeframeOf } from "../shared/TimeframePicker";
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
  deleted: { word: "Deleted", tone: "bad" },
};

const BY_NAME: AppOrder = { sort: "name", order: "asc" };

// The Apps list kept to the "other apps" of this Live map, as a click on that line opens it.
interface OtherApps extends MapView {
  visit: string; // this visit from the map, by its place in the browser's history
}

export default function AppsPage({ role }: { role: Me["role"] }) {
  const [address] = useSearchParams();
  const { key } = useLocation();
  // Each list is a page of its own, with its own box, so that neither shows what was searched in another.
  if (address.get("others") !== "true") {
    return <AppList key="all" role={role} />;
  }
  const timeframe = timeframeOf(address.get("timeframe"), address.get("from"), address.get("to"), "3-days");
  const also = appIdOf(address.get("also"));
  const measure = measureOf(address.get("measure"));
  const provider = providerOf(address.get("provider"));
  const model = (provider && address.get("model")) || undefined;
  return <AppList key={key} role={role} others={{ timeframe, measure, also, provider, model, visit: key }} />;
}

function AppList({ role, others }: { role: Me["role"]; others?: OtherApps }) {
  const isAdmin = role === "admin";
  const searchesKeys = isAdmin && !others; // a key's app may be none of the others
  const navigate = useNavigate();
  // What's searched is kept for the whole list, and apart from it for each visit from the map, so Back finds it.
  const visit = others ? ` ${others.visit}` : "";
  const [search, setSearch] = useKept(`apps search${visit}`, "");
  const [order, setOrder] = useKept(`apps order${visit}`, BY_NAME);
  const isByName = order.sort === BY_NAME.sort && order.order === BY_NAME.order; // as the gateway sorts by itself
  const query = [others && otherAppsQuery(others), !isByName && new URLSearchParams({ ...order })]
    .filter(Boolean)
    .join("&");
  const load = useCallback(() => getApps(search, undefined, query), [search, query]);
  const { list: page, asking, firstPage, reload, loadMore } = useList(load);
  const { found, asked, dropFound, findKeys } = useKeySearch(searchesKeys, `apps key search${visit}`);
  const loaded = page.state === "loaded" ? page.data : undefined;

  // The apps a key was found in come first, then those found by name or developer, each app once. While a newer
  // search is asked, the loaded rows aren't its answer, so they aren't put behind a key's apps.
  const stale = asking && found.apps.length > 0;
  const byName = stale ? [] : (loaded?.apps ?? []);
  // A key's app shows as the list has it, if it's in there: that row was loaded later.
  const apps = [
    ...inOrder(found.apps.map((byKey) => byName.find((app) => app.id === byKey.id) ?? byKey), order),
    ...byName.filter((app) => !found.apps.some((byKey) => byKey.id === app.id)),
  ];

  const more = () =>
    loadMore(
      (shown) => getApps(search, shown.apps[shown.apps.length - 1].id, query),
      (shown, next) => {
        // An app that was renamed or deleted meanwhile can come again. It moves down, so that none shows twice.
        const again = new Set(next.apps.map((app) => app.id));
        return { ...next, apps: [...shown.apps.filter((app) => !again.has(app.id)), ...next.apps] };
      }
    );

  // No apps at all, which isn't the same as a search that finds none.
  const noApps = !others && loaded && !search && !asking && !apps.length;

  // What an empty list says. An admin is told about Enter, which nothing else on the page says.
  function nothing() {
    if (others && loaded?.of === 0) {
      const { others: name, followsTimeframe } = MEASURES[others.measure];
      return `No ${name}s${whichOthers(others)}${followsTimeframe ? " in this period" : ""} any more`;
    }
    return searchesKeys && !asked ? "No apps match. Press Enter to search the keys." : "No apps match";
  }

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
          {others && loaded && (
            <div className="from-map">
              <p>{fromMap(others, loaded.of!)}</p>
              <Button onClick={() => navigate("/apps")}>Show all apps</Button>
            </div>
          )}
          <div className="filters">
            <SearchBox
              label="Search apps"
              placeholder={searchesKeys ? "Name, developer, key, or Status:unused" : "Name, developer, or Status:unused"}
              fields={searchesKeys ? APP_AND_KEY_FIELDS : APP_FIELDS}
              start={search}
              onSearch={setSearch}
              onType={dropFound}
              onEnter={findKeys}
            />
          </div>
          {/* Nothing is said while an answer is still awaited. */}
          {loaded && (
            <Apps
              apps={apps}
              matches={found.matches}
              none={asking ? undefined : nothing()}
              order={order}
              onSort={setOrder}
            />
          )}
          {loaded?.more && !stale && <LoadMore firstPage={firstPage} onPress={more} />}
        </div>
      )}
      {page.state === "loading" && <LoadingCards />}
      {page.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
    </>
  );
}

const whichOthers = ({ measure, provider, model }: MapView) =>
  `${MEASURES[measure].which}${provider ? ` at ${mapOf(measure, provider, model)}` : ""}`;

// "980 other apps with a budget at OpenAI from the Live map"
function fromMap(map: MapView, count: number) {
  const { others, followsTimeframe } = MEASURES[map.measure];
  const period = followsTimeframe ? `, ${periodWords(map.timeframe).heading}` : "";
  return `${counted(count, others)}${whichOthers(map)} from the Live map${period}`;
}

// What a row is sorted by. The gateway sorts the list by the same.
const SORT_VALUES: Record<AppOrder["sort"], (app: AppRow, place: number) => number> = {
  name: (_, place) => place,
  developers: (app) => app.developers,
  requests: (app) => app.requests_7d,
  spent: (app) => Number(app.spent),
  last_used: (app) => (app.last_used ? Date.parse(app.last_used) : 0),
};

// The apps that a key search found, in the list's order. They come by name with deleted ones last, all of them at once.
// So they're sorted here: asking again would be another look at each key.
function inOrder(apps: AppRow[], { sort, order }: AppOrder) {
  const values = new Map(apps.map((app, place) => [app, SORT_VALUES[sort](app, place)]));
  const turned = order === "desc" ? -1 : 1;
  return [...apps].sort(
    (a, b) =>
      Number(a.status === "deleted") - Number(b.status === "deleted") || turned * (values.get(a)! - values.get(b)!)
  );
}

const NO_KEYS: KeyMatches = { matches: [], apps: [] };
// What a key search found, the text it was asked for, and how many changes to apps had gone through by then.
const NOT_ASKED = { part: "", found: NO_KEYS, changes: 0 };

// Whose keys hold what's typed. Only if `allowed`, and only on Enter: each match is saved as a look in the audit.
function useKeySearch(allowed: boolean, name: string) {
  // Kept with the search, so that coming back to the page doesn't ask again: that would be another look.
  const [kept, keep] = useKept(name, NOT_ASKED);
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
    // key:8f3k asks for 8f3k, as the part alone does, and so does key:"8f3k", also without its closing quote.
    const part = typed.trim().replace(/^key:\s*(?:"([^"]*)"?$)?/i, "$1");
    if (!allowed || !part || asked === part) {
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
  return { found: allowed ? current.found : NO_KEYS, asked, dropFound, findKeys };
}

interface Sorting {
  order: AppOrder;
  onSort: (order: AppOrder) => void;
}

// A column's head that sorts by it: the most or the newest first, and names from A. Another click turns it round.
function SortHead({ by, order, onSort, num, children }: Sorting & { by: AppOrder["sort"]; num?: boolean; children: ReactNode }) {
  const on = order.sort === by;
  const down = order.order === "desc";
  const downNext = on ? !down : by !== "name";

  return (
    <th className={num ? "num" : undefined} aria-sort={on ? (down ? "descending" : "ascending") : undefined}>
      <button type="button" onClick={() => onSort({ sort: by, order: downNext ? "desc" : "asc" })}>
        {children}
        {on && (
          <Icon>
            <path d={down ? "M12 5v14M6 13l6 6 6-6" : "M12 19V5M6 11l6-6 6 6"} />
          </Icon>
        )}
      </button>
    </th>
  );
}

// `none`: what an empty list says, if it says something.
function Apps(props: Sorting & { apps: AppRow[]; matches: KeyMatches["matches"]; none?: string }) {
  const { apps, matches, none, ...sorting } = props;
  return (
    <TableBox>
      <thead>
        <tr>
          <SortHead by="name" {...sorting}>
            App
          </SortHead>
          <th>Status</th>
          <SortHead by="developers" num {...sorting}>
            Developers
          </SortHead>
          <SortHead by="requests" num {...sorting}>
            Requests (7 d)
          </SortHead>
          <SortHead by="spent" num {...sorting}>
            Spent this month
          </SortHead>
          <SortHead by="last_used" {...sorting}>
            Last used
          </SortHead>
          <th className="go" />
        </tr>
      </thead>
      <tbody>
        {apps.map((app) => (
          <Row key={app.id} app={app} matches={matches.filter((match) => match.app_id === app.id)} />
        ))}
        {none && !apps.length && <NoneRow columns={7}>{none}</NoneRow>}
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
