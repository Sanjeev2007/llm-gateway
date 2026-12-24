import { useCallback, useState, type ReactNode } from "react";
import { getMorePeople, getPeople, type PeopleLists } from "../api";
import { formatWhen } from "../shared/formatWhen";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { LoadMore } from "../shared/LoadMore";
import { NameCell } from "../shared/NameCell";
import { OnlyAdmins } from "../shared/OnlyAdmins";
import PageHead from "../shared/PageHead";
import { SearchBox } from "../shared/SearchBox";
import { StatusPill } from "../shared/StatusPill";
import { TableBox } from "../shared/TableBox";
import { Unreachable } from "../shared/Unreachable";
import { useList } from "../shared/useList";
import "./PeoplePage.css";

export default function PeoplePage() {
  const [search, setSearch] = useState("");
  const load = useCallback(() => getPeople(search), [search]);
  const { list: page, asking, firstPage, reload, loadMore } = useList(load);

  if (page.state === "failed" && page.error.type === "not_allowed") {
    return <OnlyAdmins what="people" />; // an admin until just now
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
      {/* Above what loads, so that it keeps what's typed. */}
      <div className="filters people-search">
        <SearchBox label="Search people" placeholder="Name, email, role or status" onSearch={setSearch} />
      </div>
      {page.state === "loading" && <LoadingCards count={3} />}
      {page.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
      {page.state === "loaded" && (
        // While a newer search is asked, what's shown isn't its answer: nothing is said about it yet.
        <Lists {...page.data} search={asking ? null : search} firstPage={firstPage} more={more} />
      )}
    </>
  );
}

interface ListsProps extends PeopleLists {
  search: string | null; // null: not known yet which search the lists answer
  firstPage: number | null;
  more: (name: keyof PeopleLists) => Promise<void>;
}

function Lists({ waiting, people, blocked, search, firstPage, more }: ListsProps) {
  // Whoever is looking is always in "people", so one person there and no one elsewhere means only them.
  if (search === "" && !waiting.total && people.total === 1 && !blocked.total) {
    return (
      <div className="state-box">
        <h2>Only you so far</h2>
        <p>People who sign up will be listed here.</p>
      </div>
    );
  }
  const shared = (name: keyof PeopleLists) => ({
    noMatch: !!search,
    loadMore: { firstPage, onPress: () => more(name) },
  });
  return (
    <>
      <List
        title="Waiting for approval"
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
      <List title="People" columns={["Username", "Status", "Role"]} part={people} {...shared("people")}>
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
            <td className="muted">{person.role === "admin" ? "Admin" : "Viewer"}</td>
          </Row>
        ))}
      </List>
      <List
        title="Blocked"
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
  noMatch: boolean; // there's a search, so an empty list says that nothing matches
  loadMore: { firstPage: number | null; onPress: () => Promise<void> };
  children: ReactNode;
}

function List({ title, columns, part, noMatch, loadMore, children }: ListProps) {
  return (
    <div className="card section people">
      <div className="card-h">
        <h2>{title}</h2>
        <span className="count">{part.total}</span>
      </div>
      <TableBox>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column}>{column}</th>
            ))}
            <th className="go" />
          </tr>
        </thead>
        <tbody>
          {noMatch && !part.total && (
            <tr>
              <td className="muted none" colSpan={columns.length + 1}>
                No one matches
              </td>
            </tr>
          )}
          {children}
        </tbody>
      </TableBox>
      {part.more && <LoadMore {...loadMore} />}
    </div>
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
