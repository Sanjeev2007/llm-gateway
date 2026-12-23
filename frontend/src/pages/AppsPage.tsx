import type { Me } from "../api";
import PageHead from "../shared/PageHead";

export default function AppsPage(_: { role: Me["role"] }) {
  return (
    <PageHead
      title="Apps"
      description="Apps that call the AI through the gateway. Each has one gateway key."
    />
  );
}
