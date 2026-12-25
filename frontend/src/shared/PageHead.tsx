import { useLayoutEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useLocation } from "react-router";

// The empty parts of the top line in Shell.tsx: the end of "Where you are", the title with what the page is,
// and, at the right end, the page's buttons and the demo tag.
export const CRUMB_END = "crumb-end";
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
  const [, , thing] = useLocation().pathname.split("/");
  // "Where you are" ends in a list's title, or in one thing's name. The title that stands in on a thing's page
  // while it loads goes beside it.
  const namesWhere = inner || !thing;
  const afterList = useTopLine(CRUMB_END);
  const middle = useTopLine(PAGE_TITLE);
  const side = useTopLine(PAGE_SIDE);
  const heading = (
    <h1>
      <span title={typeof title === "string" ? title : undefined}>{title}</span>
      {mark}
    </h1>
  );

  return (
    <>
      {namesWhere &&
        afterList &&
        createPortal(
          <>
            {inner && <span aria-hidden="true">/</span>}
            {heading}
          </>,
          afterList
        )}
      {middle &&
        createPortal(
          <>
            {!namesWhere && heading}
            {/* It's cut when there's no room, so the whole of it shows on hover. */}
            {description && <p title={typeof description === "string" ? description : undefined}>{description}</p>}
          </>,
          middle
        )}
      {side && createPortal(children, side)}
    </>
  );
}
