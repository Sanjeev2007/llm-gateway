import { Button } from "@ui-sdk/react/button";
import "./tables.css";

/**
 * "Load more" under a list. The button stays pending, so it can't be pressed twice, until `onPress` settles.
 * `firstPage` is useList's: a list that starts again gets a new button, also while the old one is still waiting.
 * It's null while a newer search is asked, and then the button can't be pressed.
 */
export function LoadMore({ firstPage, onPress }: { firstPage: number | null; onPress: () => Promise<unknown> }) {
  return (
    <div className="more">
      <Button key={firstPage} disabled={firstPage === null} onClick={onPress}>
        Load more
      </Button>
    </div>
  );
}
