// The box that a click on a provider opens: its state, since when, and an admin's "Mark down" or "Mark up". Northwind
// AI's has only its mode. There's one box, and each provider's row opens it.
import { Popover, PopoverContent, PopoverTitle, type createPopoverController } from "@ui-sdk/react/popover";
import { useEffect, useState } from "react";
import { getProviders, type LiveMap, type Provider } from "../../api";
import { formatWhen } from "../../shared/formatWhen";
import { MODE_WORDS } from "../../shared/providers";
import { ProviderSwitch } from "../../shared/ProviderSwitch";
import type { Act } from "../../shared/useAct";
import { useLoad } from "../../shared/useLoad";

type Shown = LiveMap["providers"][number];
export type BoxController = ReturnType<typeof createPopoverController<Provider>>;
export type StateWords = { words: string; tone: "up" | "down" | "" };

/** A provider's state in words, beside its name on the map and in its box. */
export function stateOf({ mode, state }: Shown): StateWords {
  const fake = mode && `Fake · ${MODE_WORDS[mode]}`;
  if (state === "down") return { words: "Marked down", tone: "down" };
  if (state === "failing") return { words: ["Failing", fake].filter(Boolean).join(" · "), tone: "down" };
  return fake ? { words: fake, tone: "" } : { words: "Up", tone: "up" };
}

interface Props {
  controller: BoxController;
  providers: Shown[];
  wordsId: (name: Provider) => string; // of the words on the map that the box stands under
  isAdmin: boolean;
  act: Act;
}

export function ProviderBox({ controller, providers, wordsId, isAdmin, act }: Props) {
  // Whose box it is: the row that was clicked last says.
  const [name, setName] = useState<Provider>();
  const provider = providers.find((provider) => provider.name === name);
  // The map was loaded again without this provider.
  const gone = name !== undefined && !provider;
  useEffect(() => {
    if (gone) controller.setOpen(false);
  }, [gone, controller]);

  return (
    <Popover
      controller={controller}
      modal="trap-focus" // else Tab past its end drops the focus, and a keyboard user loses their place
      onPayloadChange={(payload) => setName(payload as Provider | undefined)}
    >
      <PopoverContent className="provider-box" align="end" anchor={name && document.getElementById(wordsId(name))}>
        {provider && <Inside key={provider.name} provider={provider} isAdmin={isAdmin} act={act} />}
      </PopoverContent>
    </Popover>
  );
}

function sinceInWords(state: Shown["state"], since: string) {
  // The gateway doesn't look further back for when a failing began.
  if (state === "failing" && Date.now() - Date.parse(since) > 60 * 60 * 1000) return "For over an hour";
  // Up: when it was last marked up. It may have been failing for a while since, so it isn't "up since".
  return `${state === "up" ? "Marked up" : "Since"} ${formatWhen(since)}`;
}

function Inside({ provider, isAdmin, act }: { provider: Shown; isAdmin: boolean; act: Act }) {
  const { label, mode, state, since } = provider;
  const { words, tone } = stateOf(provider);
  const sinceWords = since && sinceInWords(state, since);

  return (
    <>
      <PopoverTitle>{label}</PopoverTitle>
      {mode ? (
        <p>Mode: {MODE_WORDS[mode]}</p>
      ) : (
        <>
          <p>
            <b className={`map-state ${tone}`}>{words}</b>
          </p>
          {sinceWords && <p className="faint">{sinceWords}</p>}
          {state === "failing" && <p className="faint">Its newest tries all failed. It's still tried.</p>}
          {isAdmin && <Switch provider={provider} act={act} />}
        </>
      )}
    </>
  );
}

// The confirm box names the other provider and says if it's down too. That's asked for when the box opens: the map may
// show one provider only.
function Switch({ provider, act }: { provider: Shown; act: Act }) {
  const [list] = useLoad(getProviders);
  if (list.state === "failed") return <p>Couldn't load the other provider's state. Close this and try again.</p>;
  if (list.state === "loading") return null;
  const other = list.data.providers.find(({ name, mode }) => name !== provider.name && mode === null)!;
  return <ProviderSwitch provider={provider} other={other} act={act} />;
}
