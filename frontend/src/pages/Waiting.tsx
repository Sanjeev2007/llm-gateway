import { Button } from "@ui-sdk/react/button";
import { AuthCard, useGatewayAction } from "../shared/AuthCard";
import { ErrorMessage } from "../shared/ErrorMessage";

// App.tsx does the checking for approval while this screen is open.
export default function Waiting({ username, onLogOut }: { username: string; onLogOut: () => Promise<void> }) {
  const { busy, error, run } = useGatewayAction();

  return (
    <AuthCard>
      <h1>Waiting for approval</h1>
      {error && (
        <ErrorMessage>{error}</ErrorMessage>
      )}
      <p className="auth-note">
        You've signed up as {username}. An admin has to approve you first. The dashboard opens by itself once they do.
      </p>
      <Button disabled={busy} onClick={() => run(onLogOut)}>
        Log out
      </Button>
    </AuthCard>
  );
}
