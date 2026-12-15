"use client";

import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import { useEffect } from "react";
import { type Control, type FieldValues, type Path, useController } from "react-hook-form";

import type { FieldSpec } from "../lib/schema-to-zod";

// The fields an adapter declares for one section, drawn from its schema without knowing the
// provider (RF-INT-01, RN-INT-07, design.md §3.9), in declared order. The form is the caller's:
// react-hook-form, with lib/schema-to-zod.ts as its check. With `section` the fields live under
// it (`credentials.<name>`), which is also the name the backend gives them in a `400
// validation_error`: `setError` with that name puts its message under the field.
//
// A `secret` field is write only (RN-INT-04): a password input the browser does not fill in, that
// starts empty even if the form was given a value for it, and that value is not sent either.
// A `boolean` is a choice between Sí and No, so "not informed" is not taken for "No".
export const SCHEMA_FIELDS_TEXTS = { yes: "Sí", no: "No", none: "Sin especificar" } as const;

type Option = Readonly<{ value: string; text: string }>;

function optionsOf(spec: FieldSpec): readonly Option[] | null {
  if (spec.type === "boolean") {
    return [
      { value: "true", text: SCHEMA_FIELDS_TEXTS.yes },
      { value: "false", text: SCHEMA_FIELDS_TEXTS.no },
    ];
  }
  return spec.type === "choice"
    ? spec.choices.map((choice) => ({ value: choice, text: choice }))
    : null;
}

type SchemaFieldProps<Values extends FieldValues, Output> = Readonly<{
  spec: FieldSpec;
  name: Path<Values>;
  control: Control<Values, unknown, Output>;
  disabled: boolean;
}>;

function SchemaField<Values extends FieldValues, Output>({
  spec,
  name,
  control,
  disabled,
}: SchemaFieldProps<Values, Output>) {
  const { field, fieldState } = useController({ name, control });
  const { ref, value, onChange, ...input } = field;
  const held: string = value ?? "";
  // A secret the person did not type came from the form's defaults: not shown, and dropped.
  const preloaded = spec.secret && !fieldState.isDirty && held !== "";
  useEffect(() => {
    if (preloaded) {
      onChange("");
    }
  }, [preloaded, onChange]);

  const options = optionsOf(spec);
  const offered = options === null || options.some((option) => option.value === held);
  const helperText = [fieldState.error?.message, spec.help_text].filter(Boolean).join(" ");
  return (
    <TextField
      {...input}
      value={preloaded || !offered ? "" : held}
      onChange={onChange}
      inputRef={ref}
      select={options !== null}
      type={spec.secret ? "password" : "text"}
      autoComplete={spec.secret ? "new-password" : "off"}
      label={spec.label}
      required={spec.required}
      disabled={disabled}
      error={fieldState.error !== undefined}
      helperText={helperText}
      margin="dense"
      fullWidth
    >
      {options !== null && !spec.required ? (
        <MenuItem value="">{SCHEMA_FIELDS_TEXTS.none}</MenuItem>
      ) : null}
      {options?.map((option) => (
        <MenuItem key={option.value} value={option.value}>
          {option.text}
        </MenuItem>
      ))}
    </TextField>
  );
}

export type SchemaFieldsProps<Values extends FieldValues, Output> = Readonly<{
  fields: readonly FieldSpec[];
  control: Control<Values, unknown, Output>;
  // The object of the form the fields live in; without it, they are the form's own fields.
  section?: string;
  disabled?: boolean;
}>;

export function SchemaFields<Values extends FieldValues, Output>({
  fields,
  control,
  section,
  disabled = false,
}: SchemaFieldsProps<Values, Output>) {
  return fields.map((spec) => (
    <SchemaField
      key={spec.name}
      spec={spec}
      name={(section === undefined ? spec.name : `${section}.${spec.name}`) as Path<Values>}
      control={control}
      disabled={disabled}
    />
  ));
}
