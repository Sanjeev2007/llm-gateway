import { Button } from "@ui-sdk/react/button";
import { createContext, useState, type ReactNode } from "react";
import { GatewayError } from "../api";
import "./auth.css";
import { ErrorMessage } from "./ErrorMessage";
import { Logo } from "./Logo";

// The centred card that Login, Sign-up, Waiting and the two pages for a forgotten password share.
export function AuthCard({ children }: { children: ReactNode }) {
  return (
    <main className="auth">
      {/* Not the company's name: the gateway tells that only to someone logged in. */}
      <div className="auth-brand">
        <Logo />
        <b>LLM Gateway</b>
      </div>
      <div className="auth-card">{children}</div>
    </main>
  );
}

// One press at a time, and the gateway's refusal as text. `then` runs even if the screen has
// gone: a sign-up or login that succeeded has already set the cookie.
export function useGatewayAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(call: () => Promise<unknown>, then?: () => void) {
    setBusy(true);
    setError("");
    try {
      await call();
      then?.();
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

// Whether the form is being sent, for the boxes in it.
export const Sending = createContext(false);

interface AuthFormProps {
  title: string;
  button?: string; // the title, if not given
  message?: string;
  send: (typed: (field: string) => string) => Promise<unknown>;
  onDone?: () => void;
  children: ReactNode;
}

// The inputs keep their own text, so what was typed stays after an error.
export function AuthForm({ title, button = title, message, send, onDone, children }: AuthFormProps) {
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
        <ErrorMessage>{error}</ErrorMessage>
      )}
      <Sending value={busy}>{children}</Sending>
      <Button type="submit" data-variant="solid" disabled={busy}>
        {button}
      </Button>
    </form>
  );
}
