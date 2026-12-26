import { useState } from "react";
import { Link } from "react-router";
import { forgotPassword } from "../api";
import { AuthCard, AuthForm } from "../shared/AuthCard";
import { TextField } from "../shared/AuthFields";
import { emailProblem } from "../shared/boxChecks";

export default function ForgotPassword() {
  const [sent, setSent] = useState(false);

  return (
    <AuthCard>
      <AuthForm
        title="Forgot password"
        button="Send link"
        message={
          sent ? "If this email has an account, a link is on its way. It works once, for one hour." : undefined
        }
        send={(typed) => forgotPassword(typed("email"))}
        onDone={() => setSent(true)}
      >
        <TextField name="email" label="Email" type="email" check={emailProblem} />
      </AuthForm>
      <p className="auth-alt">
        <Link to="/">Log in</Link>
      </p>
    </AuthCard>
  );
}
