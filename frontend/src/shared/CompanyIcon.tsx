import type { CompanyState } from "../api";
import "./shared.css";

export function CompanyIcon({ name, label }: Pick<CompanyState, "name" | "label">) {
  return (
    <span className="company-icon" data-company={name} aria-hidden="true">
      {label[0]}
    </span>
  );
}
