import { useLayoutEffect, useRef, useState } from "react";

/** The width a box has on the screen, so that a drawing in it can keep its letters' size. 0 until it's measured. */
export function useWidth() {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);

  // After every drawing too: a longer page can get a scrollbar, which takes width without a resize.
  useLayoutEffect(() => {
    const measure = () => setWidth(box.current?.clientWidth ?? 0);
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  });

  return [box, width] as const;
}
