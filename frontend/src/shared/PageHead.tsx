import { useLayoutEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { CRUMB_END } from "./Crumb";

// The other two empty parts of the top line in Shell.tsx: the title with what the page is, and, at the right
// end, the page's buttons and the demo tag.
export const PAGE_TITLE = "page-title";
export const PAGE_SIDE = "page-side";

/** A part of the top line. It isn't there yet while the frame is drawn for the first time. */
export function useTopLine(id: string) {
  const [part, setPart] = useState<HTMLElement | null>(null);
  useLayoutEffect(() => setPart(document.getElementById(id)), [id]);
  return part;
}

interface PageHeadProps {
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode; // the page's buttons
  // The title is one app's, person's or request's name: it goes after its list, as "Apps / Survey chat".
  inner?: boolean;
  mark?: ReactNode; // a pill after the title, for example "Deleted"
}

// A page's title, description and buttons, drawn in the frame's top line.
export default function PageHead({ title, description, children, inner, mark }: PageHeadProps) {
  const afterList = useTopLine(CRUMB_END);
  const middle = useTopLine(PAGE_TITLE);
  const side = useTopLine(PAGE_SIDE);
  const heading = (
    <h1>
      {/* A long name is cut, so the whole of it shows on hover. */}
      <span title={typeof title === "string" ? title : undefined}>{title}</span>
      {mark}
    </h1>
  );

  return (
    <>
      {inner &&
        afterList &&
        createPortal(
          <>
            <span aria-hidden="true">/</span>
            {heading}
          </>,
          afterList
        )}
      {middle &&
        createPortal(
          <>
            {!inner && heading}
            {description && <p>{description}</p>}
          </>,
          middle
        )}
      {side && createPortal(children, side)}
    </>
  );
}
