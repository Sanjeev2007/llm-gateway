import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { setNewPassword } from "../api";
import { AuthCard, AuthForm } from "../shared/AuthCard";
import { PasswordField } from "../shared/AuthFields";
import { LogInButton } from "../shared/LogInButton";

// Where the link in the "forgot password" email leads. Its secret stands behind the "#".
export default function NewPassword() {
  const { hash } = useLocation();
  const navigate = useNavigate();
  const [token, setToken] = useState(hash.slice(1));
  const [saved, setSaved] = useState<{ wait_minutes: number }>();

  // The secret leaves the address at once, so it isn't on the screen, in a bookmark or behind the Back button.
  // Another link opened in this same tab only changes what's behind the "#".
  useEffect(() => {
    if (hash) {
      setToken(hash.slice(1));
      setSaved(undefined);
      navigate("/new-password", { replace: true });
    }
  }, [hash]);

  if (saved) {
    return <Saved waitMinutes={saved.wait_minutes} />;
  }
  return (
    <AuthCard>
      {token ? (
        <AuthForm
          key={token} // another link starts afresh, without the last one's refusal
          title="Set a new password"
          button="Save password"
          send={async (typed) => setSaved(await setNewPassword(token, typed("password")))}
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

function Saved({ waitMinutes }: { waitMinutes: number }) {
  const wait = waitMinutes === 1 ? "1 minute" : `${waitMinutes} minutes`;

  return (
    <AuthCard>
      <h1>New password saved</h1>
      <p className="auth-note" role="status">
        You're logged out everywhere.{" "}
        {waitMinutes
          ? `You can log in in ${wait}: too many wrong passwords from here.`
          : "Log in with your new password."}
      </p>
      <LogInButton data-variant="solid" autoFocus />
    </AuthCard>
  );
}
