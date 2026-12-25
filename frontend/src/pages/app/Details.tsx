import { Button } from "@ui-sdk/react/button";
import { checkAppName, deleteApp, renameApp } from "../../api";
import { appNameProblem } from "../../shared/boxChecks";
import { CheckedBox } from "../../shared/CheckedBox";
import { areYouSure } from "../../shared/ConfirmBox";
import { useDraft } from "../../shared/useDraft";
import { useGatewayProblem } from "../../shared/useGatewayProblem";
import type { PartProps } from "../AppPage";

// The app's name, and deleting it.
export default function Details({ app, canChange, act, onDeleted }: PartProps & { onDeleted: () => void }) {
  const [name, setTyped, forget] = useDraft(app.name);

  // A name that's saved, or typed back, has nothing to say.
  const changed = name.trim() !== app.name;
  const problem = changed ? appNameProblem(name) : undefined;
  const taken = useGatewayProblem(changed && !problem ? name : undefined, (typed) => checkAppName(typed.trim(), app.id));

  async function save() {
    if (taken) return; // the box already says so
    if (await act(() => renameApp(app.id, name), "Saved · logged in the audit")) {
      forget(name);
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
              <CheckedBox
                id="app-name"
                value={name}
                onChange={(event) => setTyped(event.currentTarget.value)}
                problem={problem}
                refused={taken}
              />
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
            {changed && (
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
