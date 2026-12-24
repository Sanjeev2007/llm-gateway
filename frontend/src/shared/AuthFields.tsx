import { Field, FieldDescription, FieldError, FieldLabel } from "@ui-sdk/react/field";
import { PasswordInput, PasswordInputControl, PasswordInputToggle } from "@ui-sdk/react/password-input";
import { useState } from "react";
import { newPasswordProblem } from "./boxChecks";
import { CheckedBox } from "./CheckedBox";
import { useLateProblem } from "./useLateProblem";

interface TextFieldProps {
  name: string;
  label: string;
  type?: "email";
  check: (typed: string) => string | undefined;
}

export function TextField({ name, label, type, check }: TextFieldProps) {
  // Nothing until it's typed in, so that a box nobody reached stays quiet.
  const [typed, setTyped] = useState<string>();

  return (
    <CheckedBox
      name={name}
      label={label}
      type={type}
      autoComplete={name}
      value={typed ?? ""}
      onChange={(event) => setTyped(event.currentTarget.value)}
      problem={typed === undefined ? undefined : check(typed)}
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
