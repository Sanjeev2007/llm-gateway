import { Link } from "react-router";
import { checkSignUp, signUp } from "../api";
import { AuthCard, AuthForm } from "../shared/AuthCard";
import { PasswordField, TextField } from "../shared/AuthFields";
import { emailProblem, textProblem } from "../shared/boxChecks";

export default function SignUp({ onSignedIn }: { onSignedIn: () => void }) {
  return (
    <AuthCard>
      <AuthForm
        title="Sign up"
        send={(typed) => signUp(typed("username"), typed("password"), typed("email"))}
        onDone={onSignedIn}
      >
        <TextField
          name="username"
          label="Username"
          check={(typed) => textProblem(typed, "username")}
          ask={(typed) => checkSignUp({ username: typed.trim() })}
        />
        <PasswordField isNew />
        <TextField
          name="email"
          label="Email"
          type="email"
          check={emailProblem}
          ask={(typed) => checkSignUp({ email: typed.trim() })}
        />
      </AuthForm>
      <p className="auth-alt">
        Already have an account? <Link to="/">Log in</Link>
      </p>
    </AuthCard>
  );
}
