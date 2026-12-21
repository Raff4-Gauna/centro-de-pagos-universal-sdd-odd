"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import FormControl from "@mui/material/FormControl";
import FormControlLabel from "@mui/material/FormControlLabel";
import FormHelperText from "@mui/material/FormHelperText";
import FormLabel from "@mui/material/FormLabel";
import MenuItem from "@mui/material/MenuItem";
import Radio from "@mui/material/Radio";
import RadioGroup from "@mui/material/RadioGroup";
import TextField from "@mui/material/TextField";
import { useId } from "react";
import { type Control, type FieldValues, type Path, useController } from "react-hook-form";

import type { ProviderLookup } from "../hooks/useProviderLookups";

// How a link and a cash register get their reference to what the provider has (RN-INT-12,
// RN-INT-23, design.md §3.9): the mode, none chosen for the person; the reference typed by hand; or
// one picked from what the provider lists. The texts come from the dialog that uses them.
type FieldProps<Values extends FieldValues, Output> = Readonly<{
  control: Control<Values, unknown, Output>;
  name: Path<Values>;
  label: string;
  disabled: boolean;
}>;

export function ModeField<Values extends FieldValues, Output, Mode extends string>({
  control,
  name,
  label,
  disabled,
  modes,
  texts,
  onChange,
}: FieldProps<Values, Output> &
  Readonly<{
    modes: readonly Mode[];
    texts: Readonly<Record<Mode, string>>;
    onChange: () => void;
  }>) {
  const labelId = useId();
  const errorId = useId();
  const { field, fieldState } = useController({ name, control });
  const { error } = fieldState;
  return (
    <FormControl required error={error !== undefined} disabled={disabled}>
      <FormLabel id={labelId}>{label}</FormLabel>
      <RadioGroup
        name={field.name}
        value={field.value}
        onBlur={field.onBlur}
        onChange={(event) => {
          field.onChange(event);
          onChange();
        }}
        aria-labelledby={labelId}
        aria-describedby={error === undefined ? undefined : errorId}
      >
        {modes.map((mode, index) => (
          <FormControlLabel
            key={mode}
            value={mode}
            control={<Radio slotProps={{ input: { ref: index === 0 ? field.ref : undefined } }} />}
            label={texts[mode]}
          />
        ))}
      </RadioGroup>
      {error === undefined ? null : <FormHelperText id={errorId}>{error.message}</FormHelperText>}
    </FormControl>
  );
}

export function TypedField<Values extends FieldValues, Output>({
  control,
  name,
  label,
  disabled,
}: FieldProps<Values, Output>) {
  const { field, fieldState } = useController({ name, control });
  const { ref, ...input } = field;
  return (
    <TextField
      {...input}
      inputRef={ref}
      label={label}
      required
      autoComplete="off"
      disabled={disabled}
      error={fieldState.error !== undefined}
      helperText={fieldState.error?.message}
      fullWidth
    />
  );
}

// The list is read from the provider only on a press (useProviderLookups.ts). Looking for it again
// drops the chosen one: it may not be in the new list.
export function ImportField<Values extends FieldValues, Output>({
  control,
  name,
  label,
  disabled,
  searchLabel,
  noneText,
  lookup: { items, error, searching, search },
  errorText,
}: FieldProps<Values, Output> &
  Readonly<{
    searchLabel: string;
    noneText: string;
    lookup: ProviderLookup;
    errorText: (error: unknown) => string;
  }>) {
  const { field, fieldState } = useController({ name, control });
  const { ref, value, ...input } = field;
  const listed = error === null ? (items ?? []) : [];
  const message = fieldState.error?.message;
  return (
    <div className="tw-flex tw-flex-col tw-items-start tw-gap-3">
      <Button
        // Without a list this is where an error of the field leaves the focus.
        ref={listed.length === 0 ? ref : undefined}
        variant="outlined"
        loading={searching}
        disabled={disabled}
        onClick={() => {
          field.onChange("");
          search();
        }}
      >
        {searchLabel}
      </Button>
      {error === null || searching ? null : <Alert severity="error">{errorText(error)}</Alert>}
      {error === null && items?.length === 0 ? <Alert severity="info">{noneText}</Alert> : null}
      {listed.length === 0 ? (
        message === undefined ? null : (
          <FormHelperText error>{message}</FormHelperText>
        )
      ) : (
        <TextField
          {...input}
          value={listed.some((item) => item.ref === value) ? value : ""}
          inputRef={ref}
          select
          label={label}
          required
          disabled={disabled || searching}
          error={message !== undefined}
          helperText={message}
          fullWidth
        >
          {listed.map((item) => (
            <MenuItem key={item.ref} value={item.ref}>
              {`${item.name} (${item.ref})`}
            </MenuItem>
          ))}
        </TextField>
      )}
    </div>
  );
}
