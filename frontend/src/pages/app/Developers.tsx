import { Button } from "@ui-sdk/react/button";
import { useState } from "react";
import { addDeveloper, changeDeveloperEmail, removeDeveloper, type Developer } from "../../api";
import Icon, { PLUS_SHAPE } from "../../Icon";
import { emailProblem, textProblem } from "../../shared/boxChecks";
import { CheckedBox } from "../../shared/CheckedBox";
import { areYouSure } from "../../shared/ConfirmBox";
import { NameCell } from "../../shared/NameCell";
import { TableBox } from "../../shared/TableBox";
import type { PartProps } from "../AppPage";

// Who works on the app now.
export default function Developers({ app, canChange, act, onNewKey }: PartProps & { onNewKey: () => void }) {
  return (
    <>
      <h2 className="section-title">Developers</h2>
      <div className="card section developers">
        <TableBox>
          <thead>
            <tr>
              <th>Name</th>
              <th>Email</th>
            </tr>
          </thead>
          <tbody>
            {app.developers.map((developer) => (
              <Row
                key={developer.id}
                developer={developer}
                app={app}
                canChange={canChange}
                act={act}
                onNewKey={onNewKey}
              />
            ))}
            {!app.developers.length && (
              <tr>
                <td colSpan={2} className="muted">
                  No developers.
                </td>
              </tr>
            )}
          </tbody>
        </TableBox>
        {canChange && <AddDeveloper app={app} act={act} />}
      </div>
    </>
  );
}

type RowProps = PartProps & { developer: Developer; onNewKey: () => void };

function Row({ developer, app, canChange, act, onNewKey }: RowProps) {
  const { id, name } = developer;
  // Nothing typed yet, or what was typed is saved: the box shows the developer's email.
  const [typed, setTyped] = useState<string>();
  const email = typed ?? developer.email;

  async function save() {
    const sent = typed;
    const message = "Email saved · every app they are on shows it";
    if (await act(() => changeDeveloperEmail(id, email.trim()), message)) {
      // Something else may have been typed while this was being saved.
      setTyped((now) => (now === sent ? undefined : now));
    }
  }

  async function remove() {
    // The key the box speaks of. The gateway removes nobody if it's another one by now.
    const key = app.key;
    const sure = await areYouSure(
      `Remove ${name} from ${app.name}?`,
      key
        ? "The app's key is cancelled and a new one is made. You need to send it to the others."
        : "The app has no working key, so no new one is made."
    );
    if (sure) {
      let madeKey = false;
      await act(
        async () => {
          madeKey = (await removeDeveloper(app.id, id, key?.id ?? null)).new_key_made;
          if (madeKey) onNewKey();
        },
        () => (madeKey ? "Developer removed · copy the new key" : "Developer removed")
      );
    }
  }

  return (
    <tr>
      <td title={name}>
        <NameCell name={name} />
      </td>
      <td>
        {canChange ? (
          // Enter in the box presses Save.
          <form className="dev-row" noValidate onSubmit={(event) => event.preventDefault()}>
            <CheckedBox
              type="email"
              aria-label={`${name}'s email`}
              value={email}
              onChange={(event) => setTyped(event.currentTarget.value)}
              problem={email.trim() === developer.email ? undefined : emailProblem(email)}
            />
            {email.trim() !== developer.email && (
              <Button type="submit" onClick={save}>
                Save
              </Button>
            )}
            <Button data-variant="destructive" onClick={remove}>
              Remove
            </Button>
          </form>
        ) : (
          developer.email
        )}
      </td>
    </tr>
  );
}

// Only the boxes that were typed in are there: the others are empty and quiet.
const NOBODY: { name?: string; email?: string } = {};

function AddDeveloper({ app, act }: Pick<PartProps, "app" | "act">) {
  const [typed, setTyped] = useState(NOBODY);
  const { name, email } = typed;

  async function add() {
    const sent = typed;
    const send = () => addDeveloper(app.id, (sent.name ?? "").trim(), (sent.email ?? "").trim());
    if (await act(send, "Developer added")) {
      setTyped((now) => (now === sent ? NOBODY : now));
    }
  }

  return (
    <form className="form-foot add-developer" noValidate onSubmit={(event) => event.preventDefault()}>
      <CheckedBox
        aria-label="Developer name"
        placeholder="Name"
        value={name ?? ""}
        onChange={(event) => setTyped({ ...typed, name: event.currentTarget.value })}
        problem={name === undefined ? undefined : textProblem(name)}
      />
      <CheckedBox
        type="email"
        aria-label="Developer email"
        placeholder="Email"
        value={email ?? ""}
        onChange={(event) => setTyped({ ...typed, email: event.currentTarget.value })}
        problem={email === undefined ? undefined : emailProblem(email)}
      />
      <Button type="submit" onClick={add}>
        <Icon>{PLUS_SHAPE}</Icon>
        Add developer
      </Button>
    </form>
  );
}
