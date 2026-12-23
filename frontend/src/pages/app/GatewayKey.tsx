import { Button } from "@ui-sdk/react/button";
import { Input } from "@ui-sdk/react/input";
import { useState } from "react";
import { cancelKey, createKey, showKey, type AppDetails } from "../../api";
import { areYouSure } from "../../shared/ConfirmBox";
import { formatWhen } from "../../shared/formatWhen";
import { popUp } from "../../shared/PopUp";
import { TableBox } from "../../shared/TableBox";
import { TimeAgo } from "../../shared/TimeAgo";
import type { PartProps } from "../AppPage";

type WorkingKey = NonNullable<AppDetails["key"]>;

// "gw_8f3k…" with the rest as dots. A key that can't be unlocked has no start.
const hidden = (start: string | null) => start?.replace("…", "•".repeat(16)) ?? "—";

// The app's working key, hidden until an admin asks for it, and the ones that were cancelled.
export default function GatewayKey({ app, canChange, act }: PartProps) {
  // The full key, only while it's on screen. It never comes with the page, so it's asked for each time.
  const [held, setHeld] = useState<{ key: string; isNew?: boolean }>();
  const working = app.key;
  // A key in hand that isn't the working one any more (cancelled or replaced meanwhile) isn't shown.
  const full = working?.start && held?.key.startsWith(working.start.slice(0, -1)) ? held : undefined;

  const create = () =>
    act(
      async () => setHeld({ ...(await createKey(app.id)), isNew: true }),
      "Key created · logged in the audit"
    );

  const show = () => act(async () => setHeld(await showKey(app.id)), "Key shown · this look is saved in the audit");

  // Copying gives the full key, so the gateway saves it as a look too.
  const copy = () =>
    act(async () => {
      const { key } = await showKey(app.id);
      try {
        await navigator.clipboard.writeText(key);
        popUp("Copied");
      } catch {
        // Some browsers refuse to copy after waiting for an answer. The look is saved, so the key is shown.
        setHeld((was) => ({ key, isNew: was?.isNew }));
        popUp("The browser didn't let it be copied. Copy it from the box.");
      }
    });

  async function cancel(keyId: number) {
    const sure = await areYouSure(`Cancel ${app.name}'s key?`, "The app stops working at once, until a new key is created.");
    if (sure && (await act(() => cancelKey(app.id, keyId), "Key cancelled · logged in the audit"))) {
      setHeld(undefined);
    }
  }

  return (
    <>
      <h2 className="section-title">Gateway key</h2>
      <div className="card section">
        <div className="frow">
          <b>Key</b>
          <div>
            {!working ? (
              <div className="val muted">
                {!app.deleted
                  ? "No key yet. The app can't call the gateway until you create one."
                  : app.cancelled_keys.length
                    ? "Key cancelled when the app was deleted."
                    : "No key."}
              </div>
            ) : !canChange ? (
              <div className="val">{working.start ?? "—"}</div>
            ) : (
              <>
                <div className="keybox">
                  <Input aria-label="Key" readOnly value={full?.key ?? hidden(working.start)} />
                  {!full?.isNew && <Button onClick={full ? () => setHeld(undefined) : show}>{full ? "Hide" : "Show"}</Button>}
                  <Button onClick={copy}>Copy</Button>
                </div>
                <p className="help">
                  {full?.isNew ? (
                    "Copy it and give it to the developers. Later it stays hidden until you click Show, and each look goes in the audit."
                  ) : (
                    <>
                      <LastLook {...working} /> Each look, or copy, is saved in the audit.
                    </>
                  )}
                </p>
              </>
            )}
            {app.cancelled_keys.length > 0 && <CancelledKeys keys={app.cancelled_keys} />}
          </div>
        </div>
        {canChange && (
          <div className="form-foot">
            {working ? (
              <Button key="cancel" data-variant="destructive" onClick={() => cancel(working.id)}>
                Cancel key
              </Button>
            ) : (
              <Button key="create" data-variant="solid" onClick={create}>
                Create key
              </Button>
            )}
          </div>
        )}
      </div>
    </>
  );
}

function LastLook({ last_looked_at, last_looked_by }: WorkingKey) {
  if (!last_looked_at) {
    return "Nobody has looked at it yet.";
  }
  return (
    <>
      Last looked at by {last_looked_by}, <TimeAgo iso={last_looked_at} />.
    </>
  );
}

function CancelledKeys({ keys }: { keys: AppDetails["cancelled_keys"] }) {
  return (
    <TableBox>
      <thead>
        <tr>
          <th>Cancelled keys</th>
          <th>By</th>
          <th>When</th>
        </tr>
      </thead>
      <tbody>
        {keys.map((key) => (
          <tr key={key.id}>
            <td>{key.start ?? "—"}</td>
            <td>{key.cancelled_by ?? "—"}</td>
            <td>{key.cancelled_at ? formatWhen(key.cancelled_at) : "—"}</td>
          </tr>
        ))}
      </tbody>
    </TableBox>
  );
}
