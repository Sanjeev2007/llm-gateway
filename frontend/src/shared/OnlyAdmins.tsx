import { Link, Outlet } from "react-router";
import type { Me } from "../api";
import "./shared.css";

/** Around the routes that only admins may open. A viewer has no menu item for them but can still type an address. */
export function AdminRoutes({ role, what }: { role: Me["role"]; what: string }) {
  return role === "admin" ? <Outlet /> : <OnlyAdmins what={what} />;
}

export function OnlyAdmins({ what }: { what: string }) {
  return (
    <div className="state-box">
      <h1>Only admins can see {what}</h1>
      <Link className="btn" to="/">
        Go to Live map
      </Link>
    </div>
  );
}
