import { Field, FieldDescription, FieldLabel } from "@ui-sdk/react/field";
import { Input } from "@ui-sdk/react/input";
import { PasswordInput, PasswordInputControl, PasswordInputToggle } from "@ui-sdk/react/password-input";

export function TextField({ name, label, type }: { name: string; label: string; type?: "email" }) {
  return (
    <Field name={name}>
      <FieldLabel>{label}</FieldLabel>
      <Input type={type} autoComplete={name} />
    </Field>
  );
}

export function PasswordField({ isNew }: { isNew?: boolean }) {
  return (
    <Field name="password">
      <FieldLabel>Password</FieldLabel>
      <PasswordInput autoComplete={isNew ? "new-password" : "current-password"}>
        <PasswordInputControl />
        {/* ui-sdk's stylesheet draws the eye. */}
        <PasswordInputToggle aria-label="Show password" />
      </PasswordInput>
      {isNew && <FieldDescription>At least 8 characters.</FieldDescription>}
    </Field>
  );
}
