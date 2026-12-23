import type { ReactNode } from "react";

// Shapes that more than one button draws.
export const COPY_SHAPE = (
  <>
    <rect width="14" height="14" x="8" y="8" rx="2" />
    <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
  </>
);
export const PLUS_SHAPE = <path d="M5 12h14M12 5v14" />;

// The line icons of the v5 design (Lucide shapes). The words next to them carry the meaning.
export default function Icon({ children }: { children: ReactNode }) {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}
