// The gateway's models in a list with a search box, each with its provider's icon.
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxItemIndicator,
  ComboboxList,
  ComboboxTrigger,
} from "@ui-sdk/react/combobox";
import { useState } from "react";
import type { GatewayModel, Provider } from "../api";
import { ProviderIcon } from "./ProviderIcon";
import { PROVIDER_LABELS } from "./providers";
import "./ModelPicker.css";

/** A model's name behind its provider's icon, and "Fake" on Northwind AI's. No provider: it isn't a model (any more). */
export function ModelName({ name, provider }: { name: string; provider?: Provider }) {
  return (
    <span className="model-name">
      {provider && <ProviderIcon name={provider} label={PROVIDER_LABELS[provider]} />}
      <span>{name}</span>
      {provider === "northwind" && <span className="pill">Fake</span>}
    </span>
  );
}

interface ModelPickerProps {
  label: string; // what screen readers call the button, before the model
  models: GatewayModel[];
  value: string;
  onPick: (name: string) => void;
}

export function ModelPicker({ label, models, value, onPick }: ModelPickerProps) {
  const [button, setButton] = useState<HTMLButtonElement | null>(null);
  const [query, setQuery] = useState("");

  return (
    // The search box is in the popup, so the focus goes there on opening and back to the button on closing.
    <Combobox
      value={value}
      onValueChange={(picked) => picked && onPick(picked)}
      query={query}
      onQueryChange={setQuery}
      onOpenChange={(open) => open && setQuery("")}
      onOpenChangeComplete={(open) => !open && button?.focus()}
      autoHighlight="always"
    >
      <ComboboxTrigger ref={setButton} className="model-pick" aria-label={`${label}: ${value}`}>
        <ModelName name={value} provider={models.find((model) => model.name === value)?.provider} />
      </ComboboxTrigger>
      <ComboboxContent anchor={button} className="model-list">
        <ComboboxInput autoFocus aria-label="Search models" placeholder="Search…" />
        <ComboboxEmpty>No model found</ComboboxEmpty>
        <ComboboxList>
          {models.map((model) => (
            <ComboboxItem
              key={model.name}
              value={model.name}
              label={model.name}
              keywords={[PROVIDER_LABELS[model.provider]]}
            >
              <ModelName name={model.name} provider={model.provider} />
              <ComboboxItemIndicator />
            </ComboboxItem>
          ))}
        </ComboboxList>
      </ComboboxContent>
    </Combobox>
  );
}
