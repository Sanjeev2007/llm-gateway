import { Button } from "@ui-sdk/react/button";
import "./tables.css";

/**
 * "Load more" under a list. The button stays pending, so it can't be pressed twice, until `onPress` settles.
 * `firstPage` is useList's: a list that starts again gets a new button, also while the old one is still waiting.
 */
export function LoadMore({ firstPage, onPress }: { firstPage: number; onPress: () => Promise<unknown> }) {
  return (
    <div className="more">
      <Button key={firstPage} onClick={onPress}>
        Load more
      </Button>
    </div>
  );
}
