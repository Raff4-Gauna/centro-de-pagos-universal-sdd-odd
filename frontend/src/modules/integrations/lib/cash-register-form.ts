import type { Resolver } from "react-hook-form";
import { z } from "zod";

import { zodResolver } from "@/lib/form-resolver";

import type { NewCashRegister, RegisterMode } from "../hooks/useCashRegisters";
import type { Integration } from "../hooks/useIntegrations";

// The form of a cash register (RF-INT-09, RN-INT-12, design.md §3.9, §4.6): its name and, when it is
// created, where its point of sale at the provider comes from. Editing only renames it.
export type RegisterValues = { name: string; mode: string; provider_ref: string };
export type RegisterOutput = { name: string; mode: RegisterMode; provider_ref: string };

export const REGISTER_NAME_MAX_LENGTH = 120;
export const PROVIDER_REF_MAX_LENGTH = 128;

export const REGISTER_FORM_ERRORS = {
  nameRequired: "El nombre es obligatorio.",
  nameTooLong: `Como máximo ${REGISTER_NAME_MAX_LENGTH} caracteres.`,
  mode: "Elegí una de las opciones.",
  pos: "Elegí un punto de venta de la lista.",
  reference: "Completá la referencia del punto de venta.",
  referenceTooLong: `Como máximo ${PROVIDER_REF_MAX_LENGTH} caracteres.`,
} as const;

const TEXTS = REGISTER_FORM_ERRORS;

// A provider that manages points of sale creates or imports one; with any other it is only linked
// by hand (Q-438 a). It comes from the capability, never from which provider it is.
export function registerModes({
  capabilities,
}: Pick<Integration, "capabilities">): readonly RegisterMode[] {
  return capabilities.includes("pos_management") ? ["create", "import"] : ["manual"];
}

// Renaming asks for nothing else: it is checked as the one mode that takes no reference.
export const RENAME_MODES: readonly RegisterMode[] = ["create"];

// With one mode there is nothing to choose.
export function registerValues(name: string, modes: readonly RegisterMode[]): RegisterValues {
  return { name, mode: modes.length === 1 ? modes[0]! : "", provider_ref: "" };
}

// Code points, as Python's `len`.
const atMost = (length: number) => (value: string) => [...value].length <= length;

const nameSchema = z
  .string()
  .trim()
  .min(1, TEXTS.nameRequired)
  .refine(atMost(REGISTER_NAME_MAX_LENGTH), TEXTS.nameTooLong);

function referenceSchema(mode: string) {
  if (mode === "import") {
    // Opaque, as the provider lists it: not trimmed.
    return z.string().min(1, TEXTS.pos);
  }
  return mode === "manual"
    ? z
        .string()
        .trim()
        .min(1, TEXTS.reference)
        .refine(atMost(PROVIDER_REF_MAX_LENGTH), TEXTS.referenceTooLong)
    : z.string();
}

// What the reference has to be depends on the mode the form holds when it is checked.
export function registerResolver(
  modes: readonly RegisterMode[],
): Resolver<RegisterValues, unknown, RegisterOutput> {
  return (values, context, options) => {
    const schema = z.object({
      name: nameSchema,
      mode: z
        .string()
        .refine((value): value is RegisterMode => modes.some((mode) => mode === value), {
          error: TEXTS.mode,
        }),
      provider_ref: referenceSchema(values.mode),
    }) satisfies z.ZodType<RegisterOutput, RegisterValues>;
    return zodResolver(schema)(values, context, options);
  };
}

// `provider_ref` goes only with the modes that take one: with `create` the backend refuses it.
export function registerBody(
  branchId: string,
  { name, mode, provider_ref }: RegisterOutput,
): NewCashRegister {
  return { branch_id: branchId, name, mode, ...(mode === "create" ? {} : { provider_ref }) };
}
