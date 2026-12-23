import { Link } from "react-router";
import type { Me } from "../api";
import PageHead from "../shared/PageHead";

export default function AuditPage({ role }: { role: Me["role"] }) {
  // A viewer has no menu item for this page but can still type its address.
  if (role !== "admin") {
    return (
      <div className="state-box">
        <h1>Only admins can see the audit</h1>
        <Link className="btn" to="/">
          Go to Live map
        </Link>
      </div>
    );
  }
  return <PageHead title="Audit" description="Who did what and when. Kept forever." />;
}
