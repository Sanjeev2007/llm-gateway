import type { ReactNode } from "react";
import "./shared.css";

// A refusal, in v5's red box above what was sent.
export function ErrorMessage({ children }: { children: ReactNode }) {
  return (
    <div className="auth-msg" role="alert">
      {children}
    </div>
  );
}
