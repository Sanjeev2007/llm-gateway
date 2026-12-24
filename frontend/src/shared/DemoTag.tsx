import { createPortal } from "react-dom";
import { PAGE_SIDE, useTopLine } from "./PageHead";
import "./shared.css";

// v5's label for money from the demo price list, at the right end of the frame's top line.
export function DemoTag() {
  const side = useTopLine(PAGE_SIDE);
  return side && createPortal(<span className="demo-tag">Demo prices</span>, side);
}
