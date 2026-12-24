import { Button } from "@ui-sdk/react/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@ui-sdk/react/select";
import { useState } from "react";
import {
  getProviders,
  markProviderDown,
  markProviderUp,
  setFakeMode,
  type FakeMode,
  type Me,
  type ProviderState,
} from "../api";
import { areYouSure } from "../shared/ConfirmBox";
import { LoadingCards } from "../shared/LoadingCards";
import PageHead from "../shared/PageHead";
import { MODE_WORDS } from "../shared/providers";
import { ProviderIcon } from "../shared/ProviderIcon";
import { Unreachable } from "../shared/Unreachable";
import { useAct, type Act } from "../shared/useAct";
import { useLoad } from "../shared/useLoad";
import "../shared/tables.css";
import "./ProvidersPage.css";

const MODES = Object.entries(MODE_WORDS).map(([value, label]) => ({ value: value as FakeMode, label }));

export default function ProvidersPage({ role }: { role: Me["role"] }) {
  const [page, reload] = useLoad(getProviders);
  const isAdmin = role === "admin";

  const act = useAct(reload);

  const providers = page.state === "loaded" ? page.data.providers : [];
  const real = providers.filter((provider) => provider.mode === null);
  const fake = providers.find((provider) => provider.mode !== null);

  return (
    <>
      <PageHead
        title="Providers"
        description={
          isAdmin
            ? "Mark a provider down to send every request to the backup. Changes go in the audit."
            : "Which providers are up or down, and the fake provider's mode."
        }
      />
      {page.state === "loading" && <LoadingCards count={2} />}
      {/* An answer with no provider at all is no more use than no answer. */}
      {(page.state === "failed" || (page.state === "loaded" && providers.length === 0)) && (
        <Unreachable underTitle onTryAgain={reload} />
      )}
      <div className="providers">
        {real.length > 0 && <RealProviders providers={real} isAdmin={isAdmin} act={act} />}
        {fake && <FakeProvider provider={fake} isAdmin={isAdmin} act={act} />}
      </div>
    </>
  );
}

function RealProviders({ providers, isAdmin, act }: { providers: ProviderState[]; isAdmin: boolean; act: Act }) {
  async function markDown({ name, label }: ProviderState) {
    const other = providers.find((provider) => provider.name !== name)!;
    const sure = await areYouSure(
      `Mark ${label} down?`,
      other.is_down
        ? `${other.label} is down too, so requests to both will be refused until you mark one up.`
        : `Requests to ${label} will go to ${other.label}, and be charged to that budget, until you mark it up.`
    );
    if (sure) {
      await act(() => markProviderDown(name), `${label} marked down`);
    }
  }

  return (
    <section className="card">
      <div className="card-h">
        <h2>Providers</h2>
      </div>
      <ul className="inner">
        {providers.map((provider) => (
          <li key={provider.name}>
            <ProviderIcon {...provider} />
            <div>
              <b>{provider.label}</b>{" "}
              <span className={`pill ${provider.is_down ? "bad" : "ok"}`}>{provider.is_down ? "Down" : "Up"}</span>
              <small>{provider.models.join(", ")}</small>
            </div>
            {isAdmin &&
              (provider.is_down ? (
                <Button
                  data-variant="solid"
                  onClick={() => act(() => markProviderUp(provider.name), `${provider.label} marked up`)}
                >
                  Mark up
                </Button>
              ) : (
                <Button data-variant="destructive" onClick={() => markDown(provider)}>
                  Mark down
                </Button>
              ))}
          </li>
        ))}
      </ul>
    </section>
  );
}

function FakeProvider({ provider, isAdmin, act }: { provider: ProviderState; isAdmin: boolean; act: Act }) {
  const saved = provider.mode!;
  // Nothing picked yet, or the pick was saved: the list shows the gateway's mode.
  const [picked, setPicked] = useState<FakeMode>();
  const mode = picked ?? saved;

  async function save() {
    if (await act(() => setFakeMode(mode), "Mode saved · logged in the audit")) {
      // Another mode may have been picked while this one was being saved.
      setPicked((now) => (now === mode ? undefined : now));
    }
  }

  return (
    <section className="card">
      <div className="card-h">
        <h2>Fake provider</h2>
        <span className="pill">Fake</span>
      </div>
      <div className="frow fake-row">
        <b>{provider.label}</b>
        <div>
          {isAdmin ? (
            <Select<FakeMode> items={MODES} value={mode} onValueChange={(value) => value && setPicked(value)}>
              <SelectTrigger aria-label={`${provider.label} mode`}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {MODES.map((item) => (
                  <SelectItem key={item.value} value={item.value}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : (
            <div className="val">{MODE_WORDS[saved]}</div>
          )}
          <p className="help">
            Model <code>{provider.models.join(", ")}</code>. For testing. Goes back to normal after a restart.
          </p>
        </div>
      </div>
      {isAdmin && (
        <div className="form-foot">
          <Button data-variant="solid" disabled={mode === saved} onClick={save}>
            Save
          </Button>
        </div>
      )}
    </section>
  );
}
