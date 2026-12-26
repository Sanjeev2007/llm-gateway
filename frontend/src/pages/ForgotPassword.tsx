import { useState } from "react";
import { forgotPassword } from "../api";
import { AuthCard, AuthForm } from "../shared/AuthCard";
import { TextField } from "../shared/AuthFields";
import { emailProblem } from "../shared/boxChecks";
import { LogInButton } from "../shared/LogInButton";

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
      <LogInButton />
    </AuthCard>
  );
}
