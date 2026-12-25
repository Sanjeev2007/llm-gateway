import type { ReactNode } from "react";
import "./tables.css";

// A list's table. As a card's own child it fills the card (Shell.css). `children` are the <thead> and <tbody>.
export function TableBox({ children }: { children: ReactNode }) {
  return (
    <div className="tbl">
      <table>{children}</table>
    </div>
  );
}

// The one row that says there's nothing to list, over all of the table's columns.
export function NoneRow({ columns, children }: { columns: number; children: ReactNode }) {
  return (
    <tr>
      <td className="muted none" colSpan={columns}>
        {children}
      </td>
    </tr>
  );
}
