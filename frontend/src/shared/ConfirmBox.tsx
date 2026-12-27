// The "Are you sure?" box. It shows in <OverlayHost /> (from "@ui-sdk/react/overlays"), mounted once.
import { confirm } from "@ui-sdk/react/alert-dialog";
import "./shared.css";

/** True only if Confirm was pressed: `if (await areYouSure("Delete X?", "What happens")) remove();` */
export function areYouSure(title: string, description: string) {
  return confirm({ title, description, confirmLabel: "Confirm" });
}

/** Takes it away unanswered, which counts as Cancel. */
export const closeConfirmBox = () => confirm.controller.close();
