import { Button } from "@ui-sdk/react/button";
import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { logOut, setNewPassword } from "../api";
import { AuthCard, AuthForm, useGatewayAction } from "../shared/AuthCard";
import { PasswordField } from "../shared/AuthFields";
import { ErrorMessage } from "../shared/ErrorMessage";

// Where the link in the "forgot password" email leads. Its secret stands behind the "#".
export default function NewPassword() {
  const { hash } = useLocation();
  const navigate = useNavigate();
  const [token, setToken] = useState(hash.slice(1));
  const [saved, setSaved] = useState(false);

  // The secret leaves the address at once, so it isn't on the screen, in a bookmark or behind the Back button.
  // Another link opened in this same tab only changes what's behind the "#".
  useEffect(() => {
    if (hash) {
      setToken(hash.slice(1));
      setSaved(false);
      navigate("/new-password", { replace: true });
    }
  }, [hash]);

  if (saved) {
    return <Saved />;
  }
  return (
    <AuthCard>
      {token ? (
        <AuthForm
          key={token} // another link starts afresh, without the last one's refusal
          title="Set a new password"
          button="Save password"
          send={(typed) => setNewPassword(token, typed("password"))}
          onDone={() => setSaved(true)}
        >
          <PasswordField isNew />
        </AuthForm>
      ) : (
        <>
          <h1>Set a new password</h1>
          <p className="auth-note">Open the link in your email again, or ask for a new one.</p>
        </>
      )}
      <p className="auth-alt">
        <Link to="/forgot-password">Ask for a new link</Link>
      </p>
    </AuthCard>
  );
}

function Saved() {
  const { busy, error, run } = useGatewayAction();
  const navigate = useNavigate();

  return (
    <AuthCard>
      <h1>New password saved</h1>
      {error && <ErrorMessage>{error}</ErrorMessage>}
      <p className="auth-note" role="status">
        You're logged out everywhere. Log in with your new password.
      </p>
      {/* Someone else can be logged in on this browser, and then their dashboard would open instead of Login. */}
      <Button data-variant="solid" autoFocus disabled={busy} onClick={() => run(logOut, () => navigate("/"))}>
        Log in
      </Button>
    </AuthCard>
  );
}
