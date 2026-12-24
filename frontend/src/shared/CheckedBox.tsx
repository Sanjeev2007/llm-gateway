import { Field, FieldDescription, FieldError, FieldLabel } from "@ui-sdk/react/field";
import { Input } from "@ui-sdk/react/input";
import type { ComponentProps } from "react";
import { useLateProblem } from "./useLateProblem";

type CheckedBoxProps = ComponentProps<typeof Input> & {
  value: string;
  label?: string;
  labelClass?: string;
  help?: string;
  // What's wrong with what was typed. Shown once typing stops.
  problem?: string;
  // What Save found, or the gateway said. Shown at once.
  refused?: string;
};

// One box, with its label, its help and its message.
export function CheckedBox({ label, labelClass, help, problem, refused, ...input }: CheckedBoxProps) {
  const late = useLateProblem(input.value, problem);
  const message = refused ?? late;

  return (
    <Field invalid={!!message}>
      {label && <FieldLabel className={labelClass}>{label}</FieldLabel>}
      <Input autoComplete="off" {...input} />
      {help && <FieldDescription>{help}</FieldDescription>}
      {message && <FieldError match>{message}</FieldError>}
    </Field>
  );
}
