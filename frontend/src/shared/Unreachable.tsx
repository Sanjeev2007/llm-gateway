import { Button } from "@ui-sdk/react/button";
import "./shared.css";

// The button stays pending, so it can't be pressed twice, while a returned promise is unsettled.
export function Unreachable({ onTryAgain, underTitle }: { onTryAgain: () => unknown; underTitle?: boolean }) {
  // A page has one h1: its title, if it got as far as drawing one.
  const Heading = underTitle ? "h2" : "h1";
  return (
    <div className="state-box err" role="alert">
      <Heading>Can't reach the gateway</Heading>
      <p>
        The dashboard couldn't load this page. Requests from apps may still be working. Check that the gateway is
        running, then try again.
      </p>
      {/* Without the click's event, which a page's reload would take for an action's message. */}
      <Button onClick={() => onTryAgain()}>Try again</Button>
    </div>
  );
}
