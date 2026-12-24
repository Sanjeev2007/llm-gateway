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
