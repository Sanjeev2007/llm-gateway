import type { Me } from "../api";
import PageHead from "../shared/PageHead";

export default function PeoplePage({ role }: { role: Me["role"] }) {
  return (
    <PageHead
      title="People"
      description={
        role === "admin"
          ? "Who can open the dashboard. Click a person to approve, change their role or remove them."
          : "Who can open the dashboard."
      }
    />
  );
}
