"use client";

import type { Control } from "react-hook-form";

import type { StoreMode } from "../hooks/useBranchLinks";
import { useProviderStores } from "../hooks/useProviderLookups";
import { LINK_ERROR_TEXTS, lookupErrorText } from "../lib/branch-link-errors";
import type { LinkOutput, LinkValues } from "../lib/branch-link-form";
import { ImportField, ModeField, TypedField } from "./ProviderReferenceFields";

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
type FieldProps = Readonly<{
  control: Control<LinkValues, unknown, LinkOutput>;
  disabled: boolean;
}>;

export function StoreModeField({
  modes,
  onChange,
  ...field
}: FieldProps & Readonly<{ modes: readonly StoreMode[]; onChange: () => void }>) {
  return (
    <ModeField
      {...field}
      name="store_mode"
      label={TEXTS.mode}
      modes={modes}
      texts={TEXTS.modes}
      onChange={onChange}
    />
  );
}

export function ManualReferenceField(field: FieldProps) {
  return <TypedField {...field} name="store_ref" label={TEXTS.reference} />;
}

export function ImportStoreField({
  organizationId,
  integrationId,
  ...field
}: FieldProps & Readonly<{ organizationId: string; integrationId: string }>) {
  return (
    <ImportField
      {...field}
      name="store_ref"
      label={TEXTS.store}
      searchLabel={TEXTS.search}
      noneText={TEXTS.noStores}
      lookup={useProviderStores(organizationId, integrationId)}
      errorText={(error) => lookupErrorText(error, LINK_ERROR_TEXTS)}
    />
  );
}
