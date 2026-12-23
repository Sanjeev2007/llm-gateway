import type { Me } from "../api";
import PageHead from "../shared/PageHead";

export default function AppPage(_: { role: Me["role"] }) {
  return <PageHead title="App" description="Its key, developers and budgets." />;
}
