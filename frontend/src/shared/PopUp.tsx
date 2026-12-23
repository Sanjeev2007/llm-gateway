// Pop-up messages. They show in <OverlayHost /> (from "@ui-sdk/react/overlays"), mounted once.
import { toast } from "@ui-sdk/react/toast";
import "./shared.css";

export function popUp(message: string) {
  // One fixed id: a new message replaces the one on screen and starts its time again.
  toast(message, { id: "pop-up", duration: 2200 });
}
