import { Button } from "@ui-sdk/react/button";
import "./shared.css";

// The button stays pending, so it can't be pressed twice, while a returned promise is unsettled.
export function Unreachable({ onTryAgain }: { onTryAgain: () => unknown }) {
  return (
    <div className="state-box err" role="alert">
      <h1>Can't reach the gateway</h1>
      <p>
        The dashboard couldn't load this page. Requests from apps may still be working. Check that the gateway is
        running, then try again.
      </p>
      {/* Without the click's event, which a page's reload would take for an action's message. */}
      <Button onClick={() => onTryAgain()}>Try again</Button>
    </div>
  );
}
