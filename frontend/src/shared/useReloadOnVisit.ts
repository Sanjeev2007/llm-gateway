import { useEffect, useRef } from "react";
import { useLocation } from "react-router";

/** Calls `reload` when a link leads to the page while it's open already, as an alert's: what's shown may be old. */
export function useReloadOnVisit(reload: () => unknown) {
  const { key } = useLocation();
  const opened = useRef(key);
  useEffect(() => {
    if (key !== opened.current) {
      reload();
    }
  }, [key]);
}
