// The provider of a page, or one model of it: a list with "All providers" first, and each provider's models under it.
// Kept like the timeframe: in the page's address (?provider=openai&model=…) too, and each page remembers it until the
// login ends.
import { getProviders, type Provider } from "../api";
import { PickList } from "./PickList";
import { PROVIDERS, PROVIDER_LABELS } from "./providers";
import { useKeptAddress } from "./useKept";
import { useLoad } from "./useLoad";
import "./ProviderPicker.css";

/** The provider that an address names, or none when it names none, or one there isn't. */
export const providerOf = (asked: string | null | undefined) => PROVIDERS.find((name) => name === asked);

/**
 * The page's provider, none for all of them, the one model of it that's picked, if one is, and how to pick others.
 * `page` names who remembers it. A provider's name that's none of them counts as none: so a link says `provider=all`
 * to open a page on all providers, whatever that page remembers.
 */
export function useProvider(page: string) {
  const [read, keep] = useKeptAddress(`${page} provider`, "provider", "model");
  const provider = providerOf(read("provider"));
  const model = provider && read("model");

  return [provider, model, (next?: Provider, nextModel?: string) => keep({ provider: next, model: nextModel })] as const;
}

/** Under the picks, while a provider is picked. They're most of what's refused, so a low "refused" would mislead. */
export function NotCounted({ model }: { model?: string }) {
  return (
    <p className="faint">
      Requests refused before any provider was called aren't in these numbers.
      {model && " Tries that failed before any words count only for the provider, not for a model."}
    </p>
  );
}

interface PickerProps {
  value?: Provider;
  model?: string;
  onPick: (next?: Provider, model?: string) => void;
}

export function ProviderPicker({ value, model, onPick }: PickerProps) {
  // The models of the settings file. Until they're there, or if they can't be had, only the providers are listed.
  const [loaded] = useLoad(getProviders);
  const settings = loaded.state === "loaded" ? loaded.data.providers : [];
  const items = [
    { value: "all", label: "All providers" },
    ...PROVIDERS.flatMap((name) => {
      const listed = settings.find((provider) => provider.name === name)?.models ?? [];
      // A picked one is in the list also when it's gone from the settings file, or the list would show nothing.
      const picked = name === value && model && !listed.includes(model) ? [model] : [];
      return [
        { value: name as string, label: PROVIDER_LABELS[name] },
        ...[...listed, ...picked].map((each) => ({ value: `${name}/${each}`, label: each, inner: true })),
      ];
    }),
  ];

  // As "openai" or "openai/gpt-6-luna". No provider's name has a slash.
  function pick(picked: string) {
    const [name, ...rest] = picked.split("/");
    onPick(providerOf(name), rest.join("/") || undefined);
  }

  return (
    <div className="provider-pick">
      <PickList
        label="Provider"
        items={items}
        value={value ? [value, model].filter(Boolean).join("/") : "all"}
        onPick={pick}
      />
    </div>
  );
}
