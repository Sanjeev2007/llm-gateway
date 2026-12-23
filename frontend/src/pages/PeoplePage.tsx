import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { getPeople, type Me, type PeopleLists } from "../api";
import Icon from "../Icon";
import { formatWhen } from "../shared/formatWhen";
import { LoadingCards } from "../shared/LoadingCards";
import { NameCell } from "../shared/NameCell";
import PageHead from "../shared/PageHead";
import { StatusPill } from "../shared/StatusPill";
import { TableBox } from "../shared/TableBox";
import { Unreachable } from "../shared/Unreachable";
import { useLoad } from "../shared/useLoad";
import "./PeoplePage.css";

export default function PeoplePage({ role }: { role: Me["role"] }) {
  const [page, reload] = useLoad(getPeople);

  return (
    <>
      <PageHead
        title="People"
        description={
          role === "admin"
            ? "Who can open the dashboard. Click a person to approve, change their role or remove them."
            : "Who can open the dashboard."
        }
      />
      {page.state === "loading" && <LoadingCards count={3} />}
      {page.state === "failed" && <Unreachable onTryAgain={reload} />}
      {page.state === "loaded" && <Lists {...page.data} />}
    </>
  );
}

function Lists({ waiting, people, blocked }: PeopleLists) {
  // Whoever is looking is always in "people", so one person there and no one elsewhere means only them.
  if (!waiting.length && people.length === 1 && !blocked.length) {
    return (
      <div className="state-box">
        <h1>Only you so far</h1>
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

// A click anywhere in the row opens the person. The link in it is for the keyboard.
function Row(props: { username: string; email: string; removed?: boolean; children: ReactNode }) {
  const navigate = useNavigate();
  // A username may contain "/" or "?", so it goes in the query.
  const address = `/people/person?${new URLSearchParams({ username: props.username })}`;

  return (
    <tr className={props.removed ? "removed" : undefined} onClick={() => navigate(address)}>
      <td>
        {/* The link opens the page itself, so the row mustn't open it a second time. */}
        <Link to={address} onClick={(event) => event.stopPropagation()}>
          <NameCell name={props.username} detail={props.email} />
        </Link>
      </td>
      {props.children}
      <td className="go">
        <Icon>
          <path d="M7 17 17 7M8 7h9v9" />
        </Icon>
      </td>
    </tr>
  );
}
