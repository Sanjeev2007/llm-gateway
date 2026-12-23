import { createPortal } from "react-dom";

// The empty end of the "Where you are" line in Shell.tsx.
export const CRUMB_END = "crumb-end";

/**
 * The name of what's open, after its list's link in the "Where you are" line. The page that knows the name
 * draws it there, so there's no copy of it. Only for what shows once an answer has come: the line is there by then.
 */
export function Crumb({ name }: { name: string }) {
  return createPortal(
    <>
      <span aria-hidden="true">/</span>
      {/* A long name is cut, so the whole of it shows on hover. */}
      <b title={name}>{name}</b>
    </>,
    document.getElementById(CRUMB_END)!
  );
}
