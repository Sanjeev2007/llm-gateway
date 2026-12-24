import { Button } from "@ui-sdk/react/button";
import { Dialog, DialogClose, DialogContent, DialogTitle } from "@ui-sdk/react/dialog";
import { useCallback, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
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
  type PersonPageDetails,
} from "../api";
import { useGatewayAction } from "../shared/AuthCard";
import { PasswordField } from "../shared/AuthFields";
import { areYouSure } from "../shared/ConfirmBox";
import { ErrorMessage } from "../shared/ErrorMessage";
import { formatWhen } from "../shared/formatWhen";
import { isStale } from "../shared/isStale";
import { LoadingCards } from "../shared/LoadingCards";
import { NotFound } from "../shared/NotFound";
import { OnlyAdmins } from "../shared/OnlyAdmins";
import PageHead from "../shared/PageHead";
import { popUp, popUpRefusal } from "../shared/PopUp";
import { ROLE_WORDS } from "../shared/roles";
import { StatusPill } from "../shared/StatusPill";
import { TableBox } from "../shared/TableBox";
import { Unreachable } from "../shared/Unreachable";
import { useAct } from "../shared/useAct";
import { useLoad } from "../shared/useLoad";
import { useOnScreen } from "../shared/useOnScreen";
import "./PersonPage.css";

// Opened as /people/person?username=raj
export default function PersonPage() {
  const [query] = useSearchParams();
  const username = query.get("username") ?? "";
  const load = useCallback(() => getPerson(username), [username]);
  const [page, reload] = useLoad(load);

  if (page.state === "loading") {
    return (
      <>
        <PageHead title="Person" />
        <LoadingCards count={2} />
      </>
    );
  }
  if (page.state === "failed") {
    if (page.error.type === "not_allowed") {
      return <OnlyAdmins what="people" />; // an admin until just now
    }
    if (page.error.type !== "not_found") {
      return <Unreachable onTryAgain={reload} />;
    }
    return <NotFound what="Person" to="/people" list="People" />;
  }
  return <Person person={page.data} reload={reload} />;
}

interface PersonProps {
  person: PersonPageDetails;
  reload: (done?: string) => Promise<void>;
}

function Person({ person, reload }: PersonProps) {
  const { username, email, status } = person;
  const navigate = useNavigate();
  const [query] = useSearchParams();
  const [resetting, setResetting] = useState(false);
  const onScreen = useOnScreen();

  // Going to the same address makes the app ask who's logged in again: the change may have been to
  // the admin's own role or login.
  function showNewState(done?: string) {
    if (onScreen.current) {
      navigate(`?${query}`, { replace: true });
    }
    return reload(done);
  }

  const act = useAct(showNewState);

  async function reject() {
    const sure = await areYouSure(
      `Reject and block ${username}?`,
      "They can't log in, and their username and email can't be used for another sign-up. An admin can unblock them later."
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
      "They go back to waiting, and an admin has to approve them again."
    );
    if (sure) {
      // The People page shows them under "Waiting for approval".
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
      <PageHead
        inner
        title={username}
        mark={
          <>
            {" "}
            <StatusPill status={status} />
          </>
        }
        description={email}
      />

      <div className="two-col">
        <div className="card section">
          <dl>
            <div className="frow">
              <dt>Email</dt>
              <dd className="val">
                {email}
                <p className="help">Budget and 3-month alerts go here (admins only).</p>
              </dd>
            </div>
            <div className="frow">
              <dt>Role</dt>
              <dd className="val">
                {status === "waiting" || status === "rejected" ? "—" : ROLE_WORDS[person.role]}
              </dd>
            </div>
          </dl>
          <div className="form-foot person-actions">
            {status === "waiting" && (
              <>
                <Button className="first" data-variant="destructive" onClick={reject}>
                  Reject and block
                </Button>
                <Button data-variant="solid" onClick={() => act(() => approvePerson(username), "Approved as Viewer")}>
                  Approve as Viewer
                </Button>
              </>
            )}
            {status === "approved" && (
              <>
                <Button data-variant="destructive" onClick={remove}>
                  Remove
                </Button>
                <Button className="first" onClick={() => setResetting(true)}>
                  Reset password
                </Button>
                <Button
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
                data-variant="solid"
                onClick={() => act(() => bringBackPerson(username), "Approved again, as a Viewer")}
              >
                Approve again (as Viewer)
              </Button>
            )}
            {status === "rejected" && (
              <>
                <span className="first">Blocked people can't sign up again with this username or email.</span>
                <Button onClick={unblock}>Remove from blocked list</Button>
              </>
            )}
          </div>
        </div>

        <RecentChanges username={username} changes={person.recent_changes} />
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
          showNewState("Password changed");
        }}
      />
    </div>
  );
}

function RecentChanges({
  username,
  changes,
}: {
  username: string;
  changes: PersonPageDetails["recent_changes"];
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
      if (refusal instanceof GatewayError && refusal.type === "not_allowed") {
        popUpRefusal(refusal); // no longer an admin: the page goes, and this dialog with it
      }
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
      {error && <ErrorMessage>{error}</ErrorMessage>}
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
