import type { ReactNode } from "react";
import "./tables.css";

// The thin box a table sits in, inside a card. `children` are the <thead> and <tbody>.
export function TableBox({ children }: { children: ReactNode }) {
  return (
    <div className="tbl">
      <table>{children}</table>
    </div>
  );
}
