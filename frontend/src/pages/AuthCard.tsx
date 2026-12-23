import { Button } from "@ui-sdk/react/button";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { GatewayError } from "../api";
import "./auth.css";

// The centred card that Login, Sign-up and Waiting share.
export function AuthCard({ children }: { children: ReactNode }) {
  return (
    <main className="auth">
      <b className="auth-brand">LLM Gateway</b>
      <div className="auth-card">{children}</div>
    </main>
  );
}

// One press at a time, the gateway's refusal as text, and nothing happens if the screen has gone.
export function useGatewayAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const shown = useRef(true);
  useEffect(() => {
    shown.current = true;
    return () => {
      shown.current = false;
    };
  }, []);

  async function run(call: () => Promise<unknown>, then?: () => void) {
    setBusy(true);
    setError("");
    try {
      await call();
      if (shown.current) {
        then?.();
      }
    } catch (refusal) {
      if (!(refusal instanceof GatewayError)) {
        throw refusal;
      }
      setError(refusal.message);
    } finally {
      setBusy(false);
    }
  }

  return { busy, error, run };
}

interface AuthFormProps {
  title: string;
  message?: string;
  send: (typed: (field: string) => string) => Promise<unknown>;
  onDone: () => void;
  children: ReactNode;
}

// The inputs keep their own text, so what was typed stays after an error.
export function AuthForm({ title, message, send, onDone, children }: AuthFormProps) {
  const { busy, error, run } = useGatewayAction();

  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        run(() => send((field) => String(form.get(field))), onDone);
      }}
    >
      <h1>{title}</h1>
      {message && !error && (
        <div className="auth-msg info" role="status">
          {message}
        </div>
      )}
      {error && (
        <div className="auth-msg" role="alert">
          {error}
        </div>
      )}
      {children}
      <Button type="submit" data-variant="solid" disabled={busy}>
        {title}
      </Button>
    </form>
  );
}
