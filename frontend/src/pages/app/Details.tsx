import { Button } from "@ui-sdk/react/button";
import { Input } from "@ui-sdk/react/input";
import { useState } from "react";
import { deleteApp, renameApp } from "../../api";
import { areYouSure } from "../../shared/ConfirmBox";
import type { PartProps } from "../AppPage";

// The app's name, and deleting it.
export default function Details({ app, canChange, act, onDeleted }: PartProps & { onDeleted: () => void }) {
  // Nothing typed yet, or what was typed is saved: the box shows the app's name.
  const [typed, setTyped] = useState<string>();
  const name = typed ?? app.name;

  async function save() {
    const sent = typed;
    if (await act(() => renameApp(app.id, name), "Saved · logged in the audit")) {
      // Something else may have been typed while this was being saved.
      setTyped((now) => (now === sent ? undefined : now));
    }
  }

  async function remove() {
    const sure = await areYouSure(
      `Delete ${app.name}?`,
      "It can't be undone. Its key is cancelled, its top-ups stop, and its developers are taken off."
    );
    if (sure) {
      await act(() => deleteApp(app.id), "App deleted · logged in the audit", onDeleted);
    }
  }

  return (
    <>
      <h2 className="section-title">Details</h2>
      {/* Enter in the box presses Save. */}
      <form className="card section" noValidate onSubmit={(event) => event.preventDefault()}>
        <div className="frow">
          <label htmlFor="app-name">App name</label>
          {canChange ? (
            <div>
              <Input id="app-name" autoComplete="off" value={name} onChange={(event) => setTyped(event.currentTarget.value)} />
              <p className="help">Renaming keeps old request IDs as they were.</p>
            </div>
          ) : (
            <div className="val">{app.name}</div>
          )}
        </div>
        {canChange && (
          <div className="form-foot">
            <Button className="first" data-variant="destructive" onClick={remove}>
              Delete app
            </Button>
            {name.trim() !== app.name && (
              <Button type="submit" data-variant="solid" onClick={save}>
                Save
              </Button>
            )}
          </div>
        )}
      </form>
    </>
  );
}
