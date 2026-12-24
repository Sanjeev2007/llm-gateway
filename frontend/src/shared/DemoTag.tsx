import { createPortal } from "react-dom";
import { PAGE_SIDE, useTopLine } from "./PageHead";
import "./shared.css";

// v5's label for money from the demo price list. `top` puts it at the right end of the frame's top line.
export function DemoTag({ top }: { top?: boolean }) {
  const side = useTopLine(PAGE_SIDE);
  const tag = <span className="demo-tag">Demo prices</span>;
  if (!top) return tag;
  return side && createPortal(tag, side);
}
