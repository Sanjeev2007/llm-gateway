import { Button } from "@ui-sdk/react/button";
import { useState } from "react";
import { getModels, setDefaultModel } from "../../api";
import { ModelName, ModelPicker } from "../../shared/ModelPicker";
import { useDraft } from "../../shared/useDraft";
import { useLoad } from "../../shared/useLoad";
import type { PartProps } from "../AppPage";

// The model of the app's requests that name none.
export default function DefaultModel({ app, canChange, act }: PartProps) {
  const [loaded, reload] = useLoad(getModels);
  const [picked, setPicked, forget] = useDraft(app.default_model);
  const [saving, setSaving] = useState(false);
  // None until they're loaded: then only the saved name shows.
  const models = loaded.state === "loaded" ? loaded.data.models : undefined;
  const saved = models?.find((model) => model.name === app.default_model);

  function pick(model: string) {
    // The saved model picked again is forgotten, so that it follows another admin's change. Not while saving: it's
    // then an undo of what's being saved.
    if (!saving && model === app.default_model) forget(picked);
    else setPicked(model);
  }

  async function save() {
    setSaving(true);
    const worked = await act(() => setDefaultModel(app.id, picked), "Saved · logged in the audit");
    setSaving(false);
    if (worked) forget(picked);
  }

  return (
    <>
      <h2 className="section-title">Default model</h2>
      <form className="card section default-model" noValidate onSubmit={(event) => event.preventDefault()}>
        <div className="frow">
          {canChange && models ? (
            <ModelPicker label="Default model" models={models} value={picked} onPick={pick} />
          ) : (
            <ModelName name={app.default_model} provider={saved?.provider} />
          )}
          {models && !saved && (
            <p className="gone" role="alert">
              {app.default_model} is no longer in the gateway's settings. A request that names no model is refused.
            </p>
          )}
          {loaded.state === "failed" && (
            <p className="help">
              Couldn't load the models. <Button onClick={() => reload()}>Try again</Button>
            </p>
          )}
        </div>
        <div className="form-foot">
          <p className="help first">Used when a request names no model. That model's provider budget pays.</p>
          {picked !== app.default_model && (
            <Button type="submit" data-variant="solid" onClick={save}>
              Save
            </Button>
          )}
        </div>
      </form>
    </>
  );
}
