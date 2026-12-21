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
import { type Control, useController } from "react-hook-form";

import type { StoreMode } from "../hooks/useBranchLinks";
import { useProviderStores } from "../hooks/useProviderLookups";
import { lookupErrorText } from "../lib/branch-link-errors";
import type { LinkOutput, LinkValues } from "../lib/branch-link-form";

// How the new link gets its reference to the provider's store (RN-INT-23, Q-424, Q-438): the modes
// the provider admits, none chosen for the person, and what the chosen one asks for.
export const STORE_FIELD_TEXTS = {
  mode: "Local en el proveedor",
  modes: {
    create: "Crear un local nuevo en el proveedor",
    import: "Importar un local que ya existe en el proveedor",
    manual: "Cargar la referencia a mano",
    none: "Sin referencia",
  },
  reference: "Referencia del local",
  store: "Local para importar",
  search: "Buscar locales",
  noStores: "La cuenta no tiene locales en el proveedor. Podés crear uno nuevo.",
} as const;

const TEXTS = STORE_FIELD_TEXTS;
type LinkControl = Control<LinkValues, unknown, LinkOutput>;

export function StoreModeField({
  modes,
  control,
  disabled,
  onChange,
}: Readonly<{
  modes: readonly StoreMode[];
  control: LinkControl;
  disabled: boolean;
  onChange: () => void;
}>) {
  const labelId = useId();
  const errorId = useId();
  const { field, fieldState } = useController({ name: "store_mode", control });
  const { error } = fieldState;
  return (
    <FormControl required error={error !== undefined} disabled={disabled}>
      <FormLabel id={labelId}>{TEXTS.mode}</FormLabel>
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
            label={TEXTS.modes[mode]}
          />
        ))}
      </RadioGroup>
      {error === undefined ? null : <FormHelperText id={errorId}>{error.message}</FormHelperText>}
    </FormControl>
  );
}

type FieldProps = Readonly<{ control: LinkControl; disabled: boolean }>;

export function ManualReferenceField({ control, disabled }: FieldProps) {
  const { field, fieldState } = useController({ name: "store_ref", control });
  const { ref, ...input } = field;
  return (
    <TextField
      {...input}
      inputRef={ref}
      label={TEXTS.reference}
      required
      autoComplete="off"
      disabled={disabled}
      error={fieldState.error !== undefined}
      helperText={fieldState.error?.message}
      fullWidth
    />
  );
}

// The stores are read from the provider only on a press (useProviderLookups.ts). Looking for them
// again drops the chosen one: it may not be in the new list.
export function ImportStoreField({
  organizationId,
  integrationId,
  control,
  disabled,
}: FieldProps & Readonly<{ organizationId: string; integrationId: string }>) {
  const { field, fieldState } = useController({ name: "store_ref", control });
  const { stores, error, searching, search } = useProviderStores(organizationId, integrationId);
  const { ref, value, ...input } = field;
  const listed = error === null ? (stores ?? []) : [];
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
        {TEXTS.search}
      </Button>
      {error === null || searching ? null : (
        <Alert severity="error">{lookupErrorText(error)}</Alert>
      )}
      {error === null && stores?.length === 0 ? (
        <Alert severity="info">{TEXTS.noStores}</Alert>
      ) : null}
      {listed.length === 0 ? (
        message === undefined ? null : (
          <FormHelperText error>{message}</FormHelperText>
        )
      ) : (
        <TextField
          {...input}
          value={listed.some((store) => store.ref === value) ? value : ""}
          inputRef={ref}
          select
          label={TEXTS.store}
          required
          disabled={disabled || searching}
          error={message !== undefined}
          helperText={message}
          fullWidth
        >
          {listed.map((store) => (
            <MenuItem key={store.ref} value={store.ref}>
              {`${store.name} (${store.ref})`}
            </MenuItem>
          ))}
        </TextField>
      )}
    </div>
  );
}
