// A real provider's button, "Mark down" or "Mark up", on the Providers page and in the Live map's box.
import { Button } from "@ui-sdk/react/button";
import { markProviderDown, markProviderUp, type ProviderState } from "../api";
import { areYouSure } from "./ConfirmBox";
import type { Act } from "./useAct";

type Switched = Pick<ProviderState, "name" | "label" | "is_down">;

/** `other` is the provider that takes its requests while it's down. Marking down asks first. */
export function ProviderSwitch({ provider, other, act }: { provider: Switched; other: Switched; act: Act }) {
  const { name, label } = provider;

  async function markDown() {
    const sure = await areYouSure(
      `Mark ${label} down?`,
      other.is_down
        ? `${other.label} is down too, so requests to both will be refused until you mark one up.`
        : `Requests to ${label} will go to ${other.label}, and be charged to that budget, until you mark it up.`
    );
    if (sure) {
      await act(() => markProviderDown(name), `${label} marked down`);
    }
  }

  return provider.is_down ? (
    <Button data-variant="solid" onClick={() => act(() => markProviderUp(name), `${label} marked up`)}>
      Mark up
    </Button>
  ) : (
    <Button data-variant="destructive" onClick={markDown}>
      Mark down
    </Button>
  );
}
