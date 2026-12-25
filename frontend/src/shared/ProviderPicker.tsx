// The provider of a page: a list with "All providers" first. Kept like the timeframe: in the page's address
// (?provider=openai) too, and each page remembers it until the login ends.
import type { Provider } from "../api";
import { PickList } from "./PickList";
import { PROVIDERS, PROVIDER_LABELS } from "./providers";
import { useKeptAddress } from "./useKept";
import "./ProviderPicker.css";

const ITEMS = [
  { value: "all" as const, label: "All providers" },
  ...PROVIDERS.map((value) => ({ value, label: PROVIDER_LABELS[value] })),
];

/**
 * The page's provider, none for all of them, and how to pick another. `page` names who remembers it.
 * A name that's none of them counts as none: so a link says `provider=all` to open a page on all providers,
 * whatever that page remembers.
 */
export function useProvider(page: string): [Provider | undefined, (next?: Provider) => void] {
  const [read, keep] = useKeptAddress(`${page} provider`, "provider");
  const asked = read("provider");
  const provider = PROVIDERS.find((name) => name === asked);

  return [provider, (next) => keep({ provider: next })];
}

export function ProviderPicker({ value, onPick }: { value?: Provider; onPick: (next?: Provider) => void }) {
  return (
    <div className="provider-pick">
      <PickList
        label="Provider"
        items={ITEMS}
        value={value ?? "all"}
        onPick={(picked) => onPick(picked === "all" ? undefined : picked)}
      />
    </div>
  );
}
