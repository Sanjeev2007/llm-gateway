import { useEffect, useRef } from "react";

/** False once the page was left: an answer that comes after that mustn't bring it back. */
export function useOnScreen() {
  const onScreen = useRef(true);
  useEffect(() => {
    onScreen.current = true;
    return () => {
      onScreen.current = false;
    };
  }, []);
  return onScreen;
}
