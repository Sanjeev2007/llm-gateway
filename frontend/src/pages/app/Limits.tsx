import { Button } from "@ui-sdk/react/button";
import { useState } from "react";
import { setLimits, type AppLimits } from "../../api";
import { CheckedBox } from "../../shared/CheckedBox";
import { formatCount } from "../../shared/formatCount";
import { LIMITS, limitProblem } from "../../shared/limits";
import type { PartProps } from "../AppPage";

type Limit = keyof AppLimits;

// The app's three limits.
export default function Limits({ app, canChange, act }: PartProps) {
  // What was typed, only in the boxes that were edited. The others show what's saved.
  const [typed, setTyped] = useState<Partial<Record<Limit, string>>>({});
  // What Save found wrong.
  const [refused, setRefused] = useState<Partial<Record<Limit, string>>>({});
  const [saving, setSaving] = useState(false);
  const changed = LIMITS.map(([limit]) => limit).filter(
    (limit) => typed[limit] !== undefined && typed[limit].trim() !== String(app.limits[limit])
  );

  function edit(limit: Limit, text: string) {
    setRefused((now) => ({ ...now, [limit]: undefined }));
    // A saved number typed back is forgotten, so that it follows another admin's change. Not while saving: it's
    // then an undo of what's being saved.
    const forget = !saving && text.trim() === String(app.limits[limit]);
    setTyped((now) => ({ ...now, [limit]: forget ? undefined : text }));
  }

  async function save() {
    const sent = typed;
    const found = Object.fromEntries(changed.map((limit) => [limit, limitProblem(sent[limit]!)]));
    setRefused(found);
    const wrong = changed.find((limit) => found[limit]);
    if (wrong) {
      document.getElementById(wrong)?.focus(); // which also scrolls it into view
      return;
    }
    const values = Object.fromEntries(changed.map((limit) => [limit, Number(sent[limit])]));
    setSaving(true);
    const worked = await act(() => setLimits(app.id, values), "Limits saved · logged in the audit");
    setSaving(false);
    if (worked) {
      // Something else may have been typed while these were being saved: that stays.
      setTyped((now) =>
        Object.fromEntries(Object.entries(now).filter(([limit, text]) => text !== sent[limit as Limit]))
      );
    }
  }

  return (
    <>
      <h2 id="limits" className="section-title">
        Limits
      </h2>
      {/* Enter in a box presses Save. */}
      <form className="card section limits" noValidate onSubmit={(event) => event.preventDefault()}>
        <div className="frow">
          {canChange ? (
            <div className="amounts">
              {LIMITS.map(([limit, label]) => (
                <CheckedBox
                  key={limit}
                  label={label}
                  labelClass="help"
                  id={limit}
                  inputMode="numeric"
                  value={typed[limit] ?? String(app.limits[limit])}
                  onChange={(event) => edit(limit, event.currentTarget.value)}
                  refused={refused[limit]}
                  problem={changed.includes(limit) ? limitProblem(typed[limit]!) : undefined}
                />
              ))}
            </div>
          ) : (
            <dl className="amounts">
              {LIMITS.map(([limit, label]) => (
                <div key={limit}>
                  <dt className="help">{label}</dt>
                  <dd>{formatCount(app.limits[limit])}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
        {canChange && (
          <div className="form-foot">
            <p className="help first">Applies straight away. Requests over a limit are refused.</p>
            {changed.length > 0 && (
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
