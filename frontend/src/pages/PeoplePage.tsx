import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from "@ui-sdk/react/collapsible";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { getMorePeople, getPeople, type PeopleAnswer, type PeopleLists } from "../api";
import { formatCount } from "../shared/formatCount";
import { formatWhen } from "../shared/formatWhen";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { LoadMore } from "../shared/LoadMore";
import { NameCell } from "../shared/NameCell";
import { OnlyAdmins } from "../shared/OnlyAdmins";
import PageHead from "../shared/PageHead";
import { ROLE_WORDS } from "../shared/roles";
import { SearchBox } from "../shared/SearchBox";
import { PEOPLE_FIELDS } from "../shared/searchFields";
import { StatusPill } from "../shared/StatusPill";
import { TableBox } from "../shared/TableBox";
import "../shared/tiles.css";
import { Unreachable } from "../shared/Unreachable";
import { useKept } from "../shared/useKept";
import { useList } from "../shared/useList";
import { useReloadOnVisit } from "../shared/useReloadOnVisit";
import "./PeoplePage.css";

type ListName = keyof PeopleLists;

// What a list's heading and its tile say.
const TITLES: Record<ListName, string> = { waiting: "Waiting for approval", people: "People", blocked: "Blocked" };

export default function PeoplePage() {
  const [search, setSearch] = useKept("people search", "");
  const load = useCallback(() => getPeople(search), [search]);
  const { list: page, asking, firstPage, reload, loadMore } = useList(load);
  useReloadOnVisit(reload);
  // Which lists are open is kept like a search. A heading changes it, and so does a tile.
  const opened = {
    waiting: useKept("people list waiting", true),
    people: useKept("people list people", true),
    blocked: useKept("people list blocked", true),
  };
  const [goingTo, setGoingTo] = useState<ListName | null>(null); // the list of the tile that was pressed
  const [emptied, setEmptied] = useState(0); // how often a tile has emptied the search

  if (page.state === "failed" && page.error.type === "not_allowed") {
    return <OnlyAdmins what="people" />; // an admin until just now
  }

  function goTo(name: ListName, data: PeopleAnswer) {
    opened[name][1](true);
    // A search can hide the list, and its tile promises the whole of it.
    if (search && (asking || !data[name].total)) {
      setSearch("");
      setEmptied(emptied + 1);
    }
    setGoingTo(name); // the list takes the page there once it shows what's asked for
  }

  function more<Name extends keyof PeopleLists>(name: Name) {
    return loadMore(
      (shown) => getMorePeople(name, shown[name].people[shown[name].people.length - 1].username, search),
      (shown, next) => {
        // Someone who was unblocked and blocked again meanwhile has moved up, so rows already shown come again.
        // They move to the end, so that none shows twice and the next "Load more" goes on from there.
        const again = new Set(next.people.map((person) => person.username));
        const kept = shown[name].people.filter((person) => !again.has(person.username));
        return { ...shown, [name]: { ...next, people: [...kept, ...next.people] } };
      }
    );
  }

  return (
    <>
      <PageHead
        title="People"
        description="Who can open the dashboard. Click a person to approve, change their role or remove them."
      />
      {page.state === "loaded" && <Tiles everyone={page.data.everyone} onPress={(name) => goTo(name, page.data)} />}
      {/* Above what loads, so that it keeps what's typed. */}
      <div className="filters people-search">
        <SearchBox
          key={emptied} // another one is empty
          label="Search people"
          placeholder="Name, email, or e.g. Role:admin"
          fields={PEOPLE_FIELDS}
          start={search}
          onSearch={(words) => {
            setGoingTo(null); // a newer search counts, not the tile before it
            setSearch(words);
          }}
        />
      </div>
      {page.state === "loading" && <LoadingCards count={3} />}
      {page.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
      {page.state === "loaded" && (
        // While a newer search is asked, what's shown isn't its answer: nothing is said about it yet.
        <Lists
          {...page.data}
          search={asking ? null : search}
          firstPage={firstPage}
          more={more}
          opened={opened}
          goingTo={asking ? null : goingTo}
          onArrived={() => setGoingTo(null)}
        />
      )}
    </>
  );
}

// Everyone is counted, whatever is searched. Someone who is alone needs no numbers.
function Tiles({ everyone, onPress }: { everyone: PeopleAnswer["everyone"]; onPress: (name: ListName) => void }) {
  if (!everyone.waiting && everyone.people === 1 && !everyone.blocked) {
    return null;
  }
  return (
    <div className="people-tiles">
      {(Object.keys(TITLES) as ListName[]).map((name) => (
        <button
          key={name}
          type="button"
          className={`card tile${name === "waiting" && everyone.waiting ? " warn" : ""}`}
          onClick={() => onPress(name)}
        >
          <span>{TITLES[name]}</span>
          <b className="figure">{formatCount(everyone[name])}</b>
        </button>
      ))}
    </div>
  );
}

interface ListsProps extends PeopleLists {
  search: string | null; // null: not known yet which search the lists answer
  firstPage: number | null;
  more: (name: ListName) => Promise<void>;
  opened: Record<ListName, readonly [boolean, (open: boolean) => void]>;
  goingTo: ListName | null;
  onArrived: () => void;
}

function Lists({ waiting, people, blocked, search, firstPage, more, opened, goingTo, onArrived }: ListsProps) {
  // Whoever is looking is always in "people", so one person there and no one elsewhere means only them.
  if (search === "" && !waiting.total && people.total === 1 && !blocked.total) {
    return (
      <div className="state-box">
        <h2>Only you so far</h2>
        <p>People who sign up will be listed here.</p>
      </div>
    );
  }
  if (search && !waiting.total && !people.total && !blocked.total) {
    return (
      <div className="state-box">
        <h2>No one matches</h2>
      </div>
    );
  }
  const shared = (name: ListName) => ({
    title: TITLES[name],
    open: opened[name][0],
    onOpenChange: opened[name][1],
    goHere: goingTo === name,
    onArrived,
    hideEmpty: search !== "", // during a search, only the lists with a match
    loadMore: { firstPage, onPress: () => more(name) },
  });
  return (
    <>
      <List
        columns={["Username", "Status", "Signed up"]}
        part={waiting}
        {...shared("waiting")}
      >
        {waiting.people.map((person) => (
          <Row key={person.username} username={person.username} email={person.email}>
            <td>
              <StatusPill status="waiting" />
            </td>
            <td className="muted">{formatWhen(person.signed_up_at)}</td>
          </Row>
        ))}
      </List>
      <List columns={["Username", "Status", "Role"]} part={people} {...shared("people")}>
        {people.people.map((person) => (
          <Row
            key={person.username}
            username={person.username}
            email={person.email}
            removed={person.status === "removed"}
          >
            <td>
              <StatusPill status={person.status} />
            </td>
            <td className="muted">{ROLE_WORDS[person.role]}</td>
          </Row>
        ))}
      </List>
      <List
        columns={["Username", "Status", "Blocked by", "Blocked on"]}
        part={blocked}
        {...shared("blocked")}
      >
        {blocked.people.map((person) => (
          <Row key={person.username} username={person.username} email={person.email}>
            <td>
              <StatusPill status="rejected" />
            </td>
            <td className="muted">{person.blocked_by ?? "—"}</td>
            <td className="muted">{person.blocked_at ? formatWhen(person.blocked_at) : "—"}</td>
          </Row>
        ))}
      </List>
    </>
  );
}

interface ListProps {
  title: string;
  columns: string[];
  part: { total: number; more: boolean };
  hideEmpty: boolean;
  loadMore: { firstPage: number | null; onPress: () => Promise<void> };
  open: boolean;
  onOpenChange: (open: boolean) => void;
  goHere: boolean; // its tile was pressed
  onArrived: () => void;
  children: ReactNode;
}

// A list that its heading collapses. Its number stays.
function List(props: ListProps) {
  const { title, columns, part, hideEmpty, loadMore, open, onOpenChange, goHere, onArrived, children } = props;
  const head = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (goHere) {
      head.current!.querySelector("button")!.focus({ preventScroll: true });
      const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      head.current!.scrollIntoView({ behavior: still ? "auto" : "smooth" });
      onArrived();
    }
  }, [goHere]);

  if (hideEmpty && !part.total) {
    return null;
  }
  return (
    <Collapsible className="card section people" open={open} onOpenChange={onOpenChange}>
      <div className="card-h" ref={head}>
        <h2>
          <CollapsibleTrigger>{title}</CollapsibleTrigger>
        </h2>
        <span className="count">{part.total}</span>
      </div>
      {/* Kept while closed, so that "Load more" still waits for its answer when the list is opened again. */}
      <CollapsiblePanel className="inner" keepMounted>
        <TableBox>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column}>{column}</th>
              ))}
              <th className="go" />
            </tr>
          </thead>
          <tbody>{children}</tbody>
        </TableBox>
        {part.more && <LoadMore {...loadMore} />}
      </CollapsiblePanel>
    </Collapsible>
  );
}

function Row(props: { username: string; email: string; removed?: boolean; children: ReactNode }) {
  return (
    <LinkRow
      // A username may contain "/" or "?", so it goes in the query.
      to={`/people/person?${new URLSearchParams({ username: props.username })}`}
      className={props.removed ? "faint" : undefined}
      first={<NameCell name={props.username} detail={props.email} />}
    >
      {props.children}
    </LinkRow>
  );
}
