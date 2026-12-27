import { Button } from "@ui-sdk/react/button";
import { Input } from "@ui-sdk/react/input";
import { useState } from "react";
import { cancelKey, createKey, showKey, type AppDetails } from "../../api";
import Icon, { COPY_SHAPE } from "../../Icon";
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
  // `page` is what the page had loaded when the key arrived.
  const [held, setHeld] = useState<{ key: string; isNew?: boolean; page: AppDetails }>();
  const working = app.key;
  // Until the page has loaded again, the key in hand is shown. After that only if it's still the working one,
  // and not one that was cancelled or replaced meanwhile.
  const isWorking = working?.start && held?.key.startsWith(working.start.slice(0, -1));
  const full = held && (held.page === app || isWorking) ? held : undefined;

  const create = () =>
    act(
      async () => setHeld({ ...(await createKey(app.id)), isNew: true, page: app }),
      "Key created · logged in the audit"
    );

  const show = () =>
    act(async () => setHeld({ ...(await showKey(app.id)), page: app }), "Key shown · this look is saved in the audit");

  // Gives what to say: the key was copied, or it's in the box to copy by hand.
  async function toClipboard(key: string, copied: string) {
    try {
      await navigator.clipboard.writeText(key);
      return copied;
    } catch {
      // Some browsers refuse to copy after waiting for an answer. Then the key is shown.
      setHeld({ key, isNew: full?.isNew, page: app });
      return "The browser didn't let it be copied. Copy it from the box.";
    }
  }

  // A key that was just created is already here. Any other is asked for, which the gateway saves as a look.
  async function copy() {
    if (full?.isNew) {
      popUp(await toClipboard(full.key, "Copied"));
      return;
    }
    let said = "";
    await act(
      async () => {
        const { key } = await showKey(app.id);
        said = await toClipboard(key, "Key copied · this look is saved in the audit");
      },
      () => said
    );
  }

  async function cancel(keyId: number) {
    const sure = await areYouSure(`Cancel ${app.name}'s key?`, "The app stops working at once, until a new key is created.");
    if (sure) {
      // The key in hand goes at once, not only when the page has loaded again, which it may not.
      await act(async () => {
        await cancelKey(app.id, keyId);
        setHeld(undefined);
      }, "Key cancelled · logged in the audit");
    }
  }

  return (
    <>
      <h2 className="section-title">Gateway key</h2>
      <div className="card section">
        <div className="frow">
          <b>Key</b>
          <div>
            {canChange && (full || working) ? (
              <>
                <div className="keybox">
                  <Input aria-label="Key" readOnly value={full?.key ?? hidden(working?.start ?? null)} />
                  {/* Keyed, or Hide would be the same button as a Show that's still waiting for the page. */}
                  {!full ? (
                    <Button key="show" onClick={show}>
                      <Icon>
                        <path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0" />
                        <circle cx="12" cy="12" r="3" />
                      </Icon>
                      Show
                    </Button>
                  ) : (
                    !full.isNew && (
                      <Button key="hide" onClick={() => setHeld(undefined)}>
                        Hide
                      </Button>
                    )
                  )}
                  <Button onClick={copy}>
                    <Icon>{COPY_SHAPE}</Icon>
                    Copy
                  </Button>
                </div>
                <p className="help">
                  {full?.isNew ? (
                    "Copy it and give it to the developers. Later it stays hidden until you click Show, and each look goes in the audit."
                  ) : (
                    <>
                      {working && <LastLook {...working} />} Each look, or copy, is saved in the audit.
                    </>
                  )}
                </p>
              </>
            ) : working ? (
              <div className="val">{working.start ?? "—"}</div>
            ) : (
              <div className="val muted">
                {app.deleted
                  ? "No working key."
                  : `No key yet. The app can't call the gateway ${canChange ? "until you create one" : "without one"}.`}
              </div>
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
              // Not while a new key is on screen and the page couldn't be loaded again.
              !full && (
                <Button key="create" data-variant="solid" onClick={create}>
                  Create key
                </Button>
              )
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
