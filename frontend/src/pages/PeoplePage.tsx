import type { ReactNode } from "react";
import { getPeople, type PeopleLists } from "../api";
import { formatWhen } from "../shared/formatWhen";
import { LinkRow } from "../shared/LinkRow";
import { LoadingCards } from "../shared/LoadingCards";
import { NameCell } from "../shared/NameCell";
import { OnlyAdmins } from "../shared/OnlyAdmins";
import PageHead from "../shared/PageHead";
import { StatusPill } from "../shared/StatusPill";
import { TableBox } from "../shared/TableBox";
import { Unreachable } from "../shared/Unreachable";
import { useLoad } from "../shared/useLoad";
import "./PeoplePage.css";

export default function PeoplePage() {
  const [page, reload] = useLoad(getPeople);

  if (page.state === "failed" && page.error.type === "not_allowed") {
    return <OnlyAdmins what="people" />; // an admin until just now
  }

  return (
    <>
      <PageHead
        title="People"
        description="Who can open the dashboard. Click a person to approve, change their role or remove them."
      />
      {page.state === "loading" && <LoadingCards count={3} />}
      {page.state === "failed" && <Unreachable underTitle onTryAgain={reload} />}
      {page.state === "loaded" && <Lists {...page.data} />}
    </>
  );
}

function Lists({ waiting, people, blocked }: PeopleLists) {
  // Whoever is looking is always in "people", so one person there and no one elsewhere means only them.
  if (!waiting.length && people.length === 1 && !blocked.length) {
    return (
      <div className="state-box">
        <h2>Only you so far</h2>
        <p>People who sign up will be listed here.</p>
      </div>
    );
  }
  return (
    <>
      <List title="Waiting for approval" columns={["Username", "Status", "Signed up"]} count={waiting.length}>
        {waiting.map((person) => (
          <Row key={person.username} username={person.username} email={person.email}>
            <td>
              <StatusPill status="waiting" />
            </td>
            <td className="muted">{formatWhen(person.signed_up_at)}</td>
          </Row>
        ))}
      </List>
      <List title="People" columns={["Username", "Status", "Role"]} count={people.length}>
        {people.map((person) => (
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
      <List title="Blocked" columns={["Username", "Status", "Blocked by", "Blocked on"]} count={blocked.length}>
        {blocked.map((person) => (
          <Row key={person.username} username={person.username} email={person.email}>
            <td>
              <StatusPill status="rejected" />
            </td>
            <td className="muted">{person.blocked_by}</td>
            <td className="muted">{formatWhen(person.blocked_at)}</td>
          </Row>
        ))}
      </List>
    </>
  );
}

function List(props: { title: string; columns: string[]; count: number; children: ReactNode }) {
  return (
    <div className="card section people">
      <div className="card-h">
        <h2>{props.title}</h2>
        <span className="count">{props.count}</span>
      </div>
      <TableBox>
        <thead>
          <tr>
            {props.columns.map((column) => (
              <th key={column}>{column}</th>
            ))}
            <th className="go" />
          </tr>
        </thead>
        <tbody>{props.children}</tbody>
      </TableBox>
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
