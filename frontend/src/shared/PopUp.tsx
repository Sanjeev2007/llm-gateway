// Pop-up messages. They show in <OverlayHost /> (from "@ui-sdk/react/overlays"), mounted once.
import { toast } from "@ui-sdk/react/toast";
import { GatewayError } from "../api";
import "./shared.css";

export function popUp(message: string) {
  // One fixed id: a new message replaces the one on screen and starts its time again.
  toast(message, { id: "pop-up", duration: 2200 });
}

// Says the gateway's refusal. Anything else is a fault in the code, so it's thrown on.
export function popUpRefusal(refusal: unknown) {
  if (!(refusal instanceof GatewayError)) {
    throw refusal;
  }
  popUp(refusal.message);
}
