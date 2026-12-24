import type { ReactNode } from "react";
import "./tables.css";

// The first whole character, also when it takes two code units, as a capital.
export function initialOf(name: string) {
  const [initial] = name;
  return initial.toUpperCase();
}

// v6's cell: round initial, the name, and often a quieter detail beside it. `mark` goes after the name.
// `unknown`: there's nobody to name, so the name is faint and the initial is "?".
export function NameCell(props: { name: string; detail?: ReactNode; mark?: ReactNode; unknown?: boolean }) {
  const { name, detail, mark, unknown } = props;
  return (
    <div className="name">
      <span className="ini" aria-hidden="true">
        {initialOf(unknown ? "?" : name)}
      </span>
      <div>
        <b className={unknown ? "faint" : undefined}>
          <span>{name}</span>
          {mark && <> {mark}</>}
        </b>
        {detail !== undefined && <span className="sub">{detail}</span>}
      </div>
    </div>
  );
}
