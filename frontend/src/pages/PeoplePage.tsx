import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from "@ui-sdk/react/collapsible";
import { useCallback, type ReactNode } from "react";
import { getMorePeople, getPeople, type PeopleLists } from "../api";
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
import { Unreachable } from "../shared/Unreachable";
import { useKept } from "../shared/useKept";
import { useList } from "../shared/useList";
import "./PeoplePage.css";

export default function PeoplePage() {
  const [search, setSearch] = useKept("people search", "");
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
        <SearchBox
          label="Search people"
          placeholder="Name, email, or e.g. Role:admin"
          fields={PEOPLE_FIELDS}
          start={search}
          onSearch={setSearch}
        />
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
  if (search && !waiting.total && !people.total && !blocked.total) {
    return (
      <div className="state-box">
        <h2>No one matches</h2>
      </div>
    );
  }
  const shared = (name: keyof PeopleLists) => ({
    hideEmpty: search !== "", // during a search, only the lists with a match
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
            <td className="muted">{ROLE_WORDS[person.role]}</td>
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
  hideEmpty: boolean;
  loadMore: { firstPage: number | null; onPress: () => Promise<void> };
  children: ReactNode;
}

// A list that its heading collapses. Its number stays.
function List({ title, columns, part, hideEmpty, loadMore, children }: ListProps) {
  // Kept like a search.
  const [open, setOpen] = useKept(`people list ${title}`, true);
  if (hideEmpty && !part.total) {
    return null;
  }
  return (
    <Collapsible className="card section people" open={open} onOpenChange={setOpen}>
      <div className="card-h">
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
