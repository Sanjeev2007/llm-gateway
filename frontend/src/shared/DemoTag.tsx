import "./shared.css";

// v5's label for money from the demo price list. `top` puts it at the right end of the "where you are" line.
export function DemoTag({ top }: { top?: boolean }) {
  return <span className={top ? "demo-tag top" : "demo-tag"}>Demo prices</span>;
}
