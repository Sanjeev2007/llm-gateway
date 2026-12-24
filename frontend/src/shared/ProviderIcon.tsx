import type { ProviderState } from "../api";
import "./shared.css";

export function ProviderIcon({ name, label }: Pick<ProviderState, "name" | "label">) {
  return (
    <span className="provider-icon" data-provider={name} aria-hidden="true">
      {label[0]}
    </span>
  );
}
