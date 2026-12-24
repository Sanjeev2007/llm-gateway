import { createPortal } from "react-dom";
import { Link } from "react-router";
import { CRUMB_END } from "./PageHead";
import "./shared.css";

// For an address that names an app, person or request which doesn't exist.
export function NotFound({ what, to, list }: { what: string; to: string; list: string }) {
  return (
    <div className="state-box">
      {/* After the list's link in "Where you are". The line is there: this shows only once an answer has come. */}
      {createPortal(
        <>
          <span aria-hidden="true">/</span>
          <b title="Not found">Not found</b>
        </>,
        document.getElementById(CRUMB_END)!
      )}
      <h1>{what} not found</h1>
      <p>Nothing here has that address.</p>
      <Link className="btn" to={to}>
        Go to {list}
      </Link>
    </div>
  );
}
