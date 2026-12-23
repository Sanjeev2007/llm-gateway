import { Link } from "react-router";
import { signUp } from "../api";
import { AuthCard, AuthForm } from "../shared/AuthCard";
import { PasswordField, TextField } from "../shared/AuthFields";

export default function SignUp({ onSignedIn }: { onSignedIn: () => void }) {
  return (
    <AuthCard>
      <AuthForm
        title="Sign up"
        send={(typed) => signUp(typed("username"), typed("password"), typed("email"))}
        onDone={onSignedIn}
      >
        <TextField name="username" label="Username" />
        <PasswordField isNew />
        <TextField name="email" label="Email" type="email" />
      </AuthForm>
      <p className="auth-alt">
        Already have an account? <Link to="/">Log in</Link>
      </p>
    </AuthCard>
  );
}
