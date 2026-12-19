import type { Resolver } from "react-hook-form";
import { z } from "zod";

import { zodResolver } from "@/lib/form-resolver";

import type { NewBranchLink, StoreMode } from "../hooks/useBranchLinks";
import type { Integration } from "../hooks/useIntegrations";
import { type FieldSpec, type SchemaOutput, schemaToZod, type SchemaValues } from "./schema-to-zod";

// The form of "Vincular integración" (RF-INT-10, RN-INT-23, design.md §3.9, §4.6): how the link gets
// its reference to the provider's store, and the data the adapter declares for a link.
export type LinkValues = { store_mode: string; store_ref: string; data: SchemaValues };
export type LinkOutput = { store_mode: StoreMode; store_ref: string; data: SchemaOutput };

export const STORE_REF_MAX_LENGTH = 128;

export const LINK_FORM_ERRORS = {
  mode: "Elegí una de las opciones.",
  store: "Elegí un local de la lista.",
  reference: "Completá la referencia del local.",
  referenceTooLong: `Como máximo ${STORE_REF_MAX_LENGTH} caracteres.`,
} as const;

// A provider that manages stores creates or imports one; with any other, the reference is typed or
// there is none (Q-438 a). It comes from the capability, never from which provider it is.
export function linkModes({ capabilities }: Integration): readonly StoreMode[] {
  return capabilities.includes("pos_management") ? ["create", "import"] : ["manual", "none"];
}

function referenceSchema(mode: string) {
  if (mode === "import") {
    // Opaque, as the provider lists it: not trimmed.
    return z.string().min(1, LINK_FORM_ERRORS.store);
  }
  return mode === "manual"
    ? z
        .string()
        .trim()
        .min(1, LINK_FORM_ERRORS.reference)
        // Code points, as Python's `len`.
        .refine(
          (value) => [...value].length <= STORE_REF_MAX_LENGTH,
          LINK_FORM_ERRORS.referenceTooLong,
        )
    : z.string();
}

// What the reference has to be depends on the mode the form holds when it is checked.
export function linkResolver(
  modes: readonly StoreMode[],
  specs: readonly FieldSpec[],
): Resolver<LinkValues, unknown, LinkOutput> {
  return (values, context, options) => {
    const schema = z.object({
      store_mode: z
        .string()
        .refine((value): value is StoreMode => modes.some((mode) => mode === value), {
          error: LINK_FORM_ERRORS.mode,
        }),
      store_ref: referenceSchema(values.store_mode),
      data: schemaToZod(specs),
    }) satisfies z.ZodType<LinkOutput, LinkValues>;
    return zodResolver(schema)(values, context, options);
  };
}

// `store_ref` goes only with the modes that take one: with the others the backend refuses it.
export function linkBody(branchId: string, values: LinkOutput): NewBranchLink {
  const { store_mode, store_ref, data } = values;
  const referred = store_mode === "import" || store_mode === "manual";
  return { branch_id: branchId, store_mode, ...(referred ? { store_ref } : {}), data };
}
