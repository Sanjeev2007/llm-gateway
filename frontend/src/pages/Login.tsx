import { Link } from "react-router";
import { logIn } from "../api";
import { AuthCard, AuthForm } from "../shared/AuthCard";
import { PasswordField, TextField } from "../shared/AuthFields";

export default function Login({ message, onSignedIn }: { message?: string; onSignedIn: () => void }) {
  return (
    <AuthCard>
      <AuthForm
        title="Log in"
        message={message}
        send={(typed) => logIn(typed("username"), typed("password"))}
        onDone={onSignedIn}
      >
        <TextField name="username" label="Username" check={(typed) => (typed.trim() ? undefined : "username needed")} />
        <PasswordField />
      </AuthForm>
      <p className="auth-alt">
        <Link to="/forgot-password">Forgot password?</Link>
      </p>
      <p className="auth-alt">
        <Link to="/signup">Sign up</Link>
      </p>
    </AuthCard>
  );
}
