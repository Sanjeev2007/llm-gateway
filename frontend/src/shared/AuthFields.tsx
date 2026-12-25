import { Field, FieldDescription, FieldError, FieldLabel } from "@ui-sdk/react/field";
import { PasswordInput, PasswordInputControl, PasswordInputToggle } from "@ui-sdk/react/password-input";
import { useContext, useRef, useState } from "react";
import { Sending } from "./AuthCard";
import { newPasswordProblem } from "./boxChecks";
import { CheckedBox } from "./CheckedBox";
import { useGatewayProblem } from "./useGatewayProblem";
import { useLateProblem } from "./useLateProblem";

interface TextFieldProps {
  name: string;
  label: string;
  type?: "email";
  check: (typed: string) => string | undefined;
  // What the gateway would say about it, like a username that's taken.
  ask?: (typed: string) => Promise<{ problem: string | null }>;
}

export function TextField({ name, label, type, check, ask }: TextFieldProps) {
  // Nothing until it's typed in, so that a box nobody reached stays quiet.
  const [typed, setTyped] = useState<string>();
  const problem = typed === undefined ? undefined : check(typed);
  const sending = useRef(false);
  sending.current = useContext(Sending);
  const taken = useGatewayProblem(
    ask && !problem ? typed : undefined,
    ask &&
      (async (text) => {
        const answer = await ask(text);
        // An answer while the form is being sent is dropped: it could call what was just saved taken.
        return sending.current ? { problem: null } : answer;
      })
  );

  return (
    <CheckedBox
      name={name}
      label={label}
      type={type}
      autoComplete={name}
      value={typed ?? ""}
      onChange={(event) => setTyped(event.currentTarget.value)}
      problem={problem}
      refused={taken}
    />
  );
}

export function PasswordField({ isNew }: { isNew?: boolean }) {
  const [typed, setTyped] = useState<string>();
  // Login only says that the box is empty: sign-up's rule is none of its business.
  const problem = useLateProblem(
    typed ?? "",
    typed === undefined || (!isNew && typed) ? undefined : newPasswordProblem(typed)
  );

  return (
    <Field name="password" invalid={!!problem}>
      <FieldLabel>Password</FieldLabel>
      <PasswordInput autoComplete={isNew ? "new-password" : "current-password"}>
        <PasswordInputControl onChange={(event) => setTyped(event.currentTarget.value)} />
        {/* ui-sdk's stylesheet draws the eye. */}
        <PasswordInputToggle aria-label="Show password" />
      </PasswordInput>
      {isNew && <FieldDescription>At least 8 characters.</FieldDescription>}
      {problem && <FieldError match>{problem}</FieldError>}
    </Field>
  );
}
