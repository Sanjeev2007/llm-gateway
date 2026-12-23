import type { ReactNode } from "react";
import "./tables.css";

// v5's two-line cell: round initial, the name, and a quieter second line. `mark` goes after the name.
export function NameCell({ name, detail, mark }: { name: string; detail: ReactNode; mark?: ReactNode }) {
  const [initial] = name; // the first whole character, also when it takes two code units
  return (
    <div className="name">
      <span className="ini" aria-hidden="true">
        {initial.toUpperCase()}
      </span>
      <div>
        <b>
          <span>{name}</span>
          {mark && <> {mark}</>}
        </b>
        <span className="sub">{detail}</span>
      </div>
    </div>
  );
}
