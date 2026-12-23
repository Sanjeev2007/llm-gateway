import { Link } from "react-router";
import { Crumb } from "./Crumb";
import "./shared.css";

// For an address that names an app, person or request which doesn't exist.
export function NotFound({ what, to, list }: { what: string; to: string; list: string }) {
  return (
    <div className="state-box">
      <Crumb name="Not found" />
      <h1>{what} not found</h1>
      <p>Nothing here has that address.</p>
      <Link className="btn" to={to}>
        Go to {list}
      </Link>
    </div>
  );
}
