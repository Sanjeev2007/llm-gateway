import { Button } from "@ui-sdk/react/button";
import { Dialog, DialogClose, DialogContent, DialogTitle } from "@ui-sdk/react/dialog";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import {
  approvePerson,
  bringBackPerson,
  changeRole,
  GatewayError,
  getPerson,
  rejectPerson,
  removePerson,
  setPassword,
  unblockPerson,
  type Me,
  type PersonPageDetails,
} from "../api";
import { useGatewayAction } from "../shared/AuthCard";
import { PasswordField } from "../shared/AuthFields";
import { areYouSure } from "../shared/ConfirmBox";
import { formatWhen } from "../shared/formatWhen";
import { LoadingCards } from "../shared/LoadingCards";
import { popUp } from "../shared/PopUp";
import { StatusPill } from "../shared/StatusPill";
import { TableBox } from "../shared/TableBox";
import { Unreachable } from "../shared/Unreachable";
import { useLoad } from "../shared/useLoad";
import "./PersonPage.css";

// Refusals that mean what's on screen is old: the person changed meanwhile, or the admin's own role did.
const STALE: GatewayError["type"][] = ["out_of_date", "not_found", "not_allowed"];

const isStale = (refusal: unknown) => refusal instanceof GatewayError && STALE.includes(refusal.type);

// Opened as /people/person?username=raj
export default function PersonPage({ role }: { role: Me["role"] }) {
  const [query] = useSearchParams();
  const username = query.get("username") ?? "";
  const load = useCallback(() => getPerson(username), [username]);
  const [page, reload] = useLoad(load);

  if (page.state === "loading") {
    return <LoadingCards count={2} />;
  }
  if (page.state === "failed") {
    if (page.error.type !== "not_found") {
      return <Unreachable onTryAgain={reload} />;
    }
    return (
      <div className="state-box">
        <h1>Person not found</h1>
        <p>Nothing here has that address.</p>
        <Link className="btn" to="/people">
          Go to People
        </Link>
      </div>
    );
  }
  return <Person person={page.data} isAdmin={role === "admin"} reload={reload} />;
}

interface PersonProps {
  person: PersonPageDetails;
  isAdmin: boolean;
  reload: () => Promise<void>;
}

function Person({ person, isAdmin, reload }: PersonProps) {
  const { username, email, status } = person;
  const navigate = useNavigate();
  const [query] = useSearchParams();
  const [resetting, setResetting] = useState(false);
  // An answer may arrive after the page was left, and mustn't bring it back.
  const onScreen = useRef(true);
  useEffect(() => {
    onScreen.current = true;
    return () => {
      onScreen.current = false;
    };
  }, []);

  // Going to the same address makes the app ask who's logged in again: the change may have been to
  // the admin's own role or login.
  function showNewState() {
    if (onScreen.current) {
      navigate(`?${query}`, { replace: true });
    }
    return reload();
  }

  // The button that called this stays pending until the returned promise settles.
  async function act(call: () => Promise<unknown>, message: string, then = showNewState) {
    try {
      await call();
    } catch (refusal) {
      if (!(refusal instanceof GatewayError)) {
        throw refusal;
      }
      popUp(refusal.message);
      if (isStale(refusal)) {
        await showNewState();
      }
      return;
    }
    popUp(message);
    await then();
  }

  async function reject() {
    const sure = await areYouSure(
      `Reject and block ${username}?`,
      "Their username and email can't sign up again until an admin removes them from the blocked list."
    );
    if (sure) {
      await act(() => rejectPerson(username), "Rejected and blocked");
    }
  }

  async function remove() {
    const sure = await areYouSure(`Remove ${username}?`, "They're logged out at once. Their username and email stay taken.");
    if (sure) {
      await act(() => removePerson(username), "Removed: logged out at once");
    }
  }

  async function unblock() {
    const sure = await areYouSure(
      `Remove ${username} from the blocked list?`,
      "Their old sign-up is deleted, and they can sign up again."
    );
    if (sure) {
      // There's no person left to show.
      await act(
        () => unblockPerson(username),
        "Removed from the blocked list",
        async () => {
          if (onScreen.current) {
            navigate("/people");
          }
        }
      );
    }
  }

  const newRole = person.role === "admin" ? "viewer" : "admin";

  return (
    <div className="person">
      <div className="page-head">
        <div className="avatar" aria-hidden="true">
          {username.slice(0, 2).toUpperCase()}
        </div>
        <div>
          <h1>
            {username} <StatusPill status={status} />
          </h1>
          <p>{email}</p>
        </div>
      </div>

      <div className="card section">
        <dl>
          <div>
            <dt>Username</dt>
            <dd>{username}</dd>
          </div>
          <div>
            <dt>Email</dt>
            <dd>
              {email}
              <small>Budget and 3-month alerts go here (admins only).</small>
            </dd>
          </div>
          <div>
            <dt>Role</dt>
            <dd>{status === "waiting" || status === "rejected" ? "—" : person.role === "admin" ? "Admin" : "Viewer"}</dd>
          </div>
        </dl>
        {isAdmin && (
          <div className="person-actions">
            {status === "waiting" && (
              <>
                <Button data-variant="destructive" onClick={reject}>
                  Reject and block
                </Button>
                <Button
                  className="last"
                  data-variant="solid"
                  onClick={() => act(() => approvePerson(username), "Approved as Viewer")}
                >
                  Approve as Viewer
                </Button>
              </>
            )}
            {status === "approved" && (
              <>
                <Button data-variant="destructive" onClick={remove}>
                  Remove
                </Button>
                <Button onClick={() => setResetting(true)}>Reset password</Button>
                <Button
                  className="last"
                  data-variant="solid"
                  onClick={() =>
                    act(
                      () => changeRole(username, newRole),
                      `${username} is now ${newRole === "admin" ? "an Admin" : "a Viewer"}`
                    )
                  }
                >
                  {newRole === "admin" ? "Make Admin" : "Make Viewer"}
                </Button>
              </>
            )}
            {status === "removed" && (
              <Button
                className="last"
                data-variant="solid"
                onClick={() => act(() => bringBackPerson(username), "Approved again, as a Viewer")}
              >
                Approve again (as Viewer)
              </Button>
            )}
            {status === "rejected" && (
              <>
                <span>Blocked people can't sign up again with this username or email.</span>
                <Button className="last" onClick={unblock}>
                  Remove from blocked list
                </Button>
              </>
            )}
          </div>
        )}
      </div>

      {/* Outside the buttons above, so a refusal stays readable while the page behind it loads again. */}
      <PasswordDialog
        username={username}
        open={resetting}
        onOpenChange={setResetting}
        onStale={showNewState}
        onSaved={() => {
          setResetting(false);
          popUp("Password changed");
          showNewState();
        }}
      />

      {person.recent_changes && <RecentChanges username={username} changes={person.recent_changes} />}
    </div>
  );
}

function RecentChanges({
  username,
  changes,
}: {
  username: string;
  changes: NonNullable<PersonPageDetails["recent_changes"]>;
}) {
  return (
    <div className="card">
      <div className="card-h">
        <h2>Recent changes about {username}</h2>
      </div>
      <TableBox>
        <thead>
          <tr>
            <th>When</th>
            <th>Who</th>
            <th>What</th>
          </tr>
        </thead>
        <tbody>
          {!changes.length && (
            <tr>
              <td className="muted" colSpan={3}>
                No changes yet
              </td>
            </tr>
          )}
          {changes.map((change) => (
            <tr key={change.id}>
              <td className="muted">{formatWhen(change.when)}</td>
              <td>{change.who ?? "The gateway"}</td>
              <td>
                {change.what}
                {change.from && change.to && (
                  <span className="values">
                    {" "}
                    ({change.from} → {change.to})
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </TableBox>
    </div>
  );
}

interface PasswordDialogProps {
  username: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onStale: () => void;
  onSaved: () => void;
}

// It can't be closed while saving, so the answer is always seen, and by the dialog that asked.
function PasswordDialog({ username, open, onOpenChange, onStale, onSaved }: PasswordDialogProps) {
  const [saving, setSaving] = useState(false);

  async function save(password: string) {
    setSaving(true);
    try {
      await setPassword(username, password);
    } catch (refusal) {
      if (isStale(refusal)) {
        onStale();
      }
      throw refusal;
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange} dismissible={!saving}>
      <DialogContent className="password-dialog">
        <DialogTitle>Reset password for {username}</DialogTitle>
        <PasswordForm saving={saving} save={save} onSaved={onSaved} />
      </DialogContent>
    </Dialog>
  );
}

// Its own component, so that what was typed and any refusal are gone when the dialog opens again.
function PasswordForm(props: { saving: boolean; save: (password: string) => Promise<void>; onSaved: () => void }) {
  const { error, run } = useGatewayAction();

  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        const password = String(new FormData(event.currentTarget).get("password"));
        run(() => props.save(password), props.onSaved);
      }}
    >
      {error && (
        <div className="auth-msg" role="alert">
          {error}
        </div>
      )}
      <PasswordField isNew />
      <div className="dialog-buttons">
        <DialogClose disabled={props.saving}>Cancel</DialogClose>
        <Button type="submit" data-variant="solid" disabled={props.saving}>
          Save
        </Button>
      </div>
    </form>
  );
}
