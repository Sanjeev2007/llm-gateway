import type { Me } from "../api";
import PageHead from "../shared/PageHead";

export default function CompaniesPage(_: { role: Me["role"] }) {
  return (
    <PageHead
      title="Companies"
      description="Which AI companies are up or down, and the fake provider's mode."
    />
  );
}
