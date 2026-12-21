import type { ApiError, ProblemFieldError } from "@/lib/problem";

import { CONNECTION_FORM_ERRORS } from "./create-integration-form";
import {
  ACTION_ERROR_TEXTS,
  type ActionRefusal,
  actionRefusalOf,
} from "./integration-action-errors";
import { type FieldSpec, SCHEMA_FIELD_ERRORS } from "./schema-to-zod";
import { isUncertain } from "./uncertain";

// What a failed edit of the name and the configuration says (RF-INT-04, design.md §6.1, §6.2), with
// the rules of integration-action-errors.ts: the UI's own texts, never the `detail` nor a message
// of the answer, and an uncertain one is neither done nor failed. Here `name` is the form's path.
// A `409 conflict` is always the name of another active integration, also after an uncertain try:
// saving the same name again on this one does not clash with itself.
// None says that nothing was saved: an earlier try of the same dialog may have been.
export const EDIT_ERROR_TEXTS = {
  forbidden: "No tenés permiso para cambiar esta integración.",
  uncertain:
    "No pudimos confirmar si los cambios se guardaron. Antes de volver a intentarlo, revisá en el detalle los valores actuales.",
  notSaved: "Este intento no se guardó. Revisá los datos marcados.",
  invalid:
    "Este intento no se guardó: hay datos que no se aceptan. Revisalos y volvé a intentarlo.",
  unread:
    "No pudimos leer los datos actuales de la integración, así que este intento no se guardó. Volvé a intentarlo.",
} as const;

const TEXTS = EDIT_ERROR_TEXTS;

// The current values could not be read before saving: nothing was sent.
export class UnreadError extends Error {
  override readonly name = "UnreadError";
}

function fieldOf({ field, code }: ProblemFieldError, specs: readonly FieldSpec[]) {
  if (field === "name") {
    const { nameRequired, nameTooLong, nameInvalid } = CONNECTION_FORM_ERRORS;
    const others = code === "max_length" ? nameTooLong : nameInvalid;
    return { name: field, message: code === "blank" ? nameRequired : others };
  }
  const spec = specs.find(({ name }) => field === `configuration.${name}`);
  if (spec === undefined) {
    return null;
  }
  const { required, invalid } = SCHEMA_FIELD_ERRORS;
  return { name: field, message: (code === "required" ? required : invalid)(spec.label) };
}

function refused(message: string, fields: ActionRefusal["fields"] = []): ActionRefusal {
  return { message, fields, final: false, uncertain: false };
}

function looseText(errors: readonly ProblemFieldError[]): string {
  if (errors.some(({ code }) => code === "too_large")) {
    return ACTION_ERROR_TEXTS.tooLarge;
  }
  return errors.some(({ code }) => code === "unknown_field")
    ? ACTION_ERROR_TEXTS.schemaChanged
    : TEXTS.invalid;
}

export function editRefusalOf(error: unknown, specs: readonly FieldSpec[]): ActionRefusal {
  if (error instanceof UnreadError) {
    return refused(TEXTS.unread);
  }
  if (isUncertain(error)) {
    return { ...refused(TEXTS.uncertain), uncertain: true };
  }
  const { code, fieldErrors } = error as ApiError;
  if (code === "conflict") {
    const taken = { name: "name", message: CONNECTION_FORM_ERRORS.nameTaken };
    return refused(TEXTS.notSaved, [taken]);
  }
  if (code === "forbidden") {
    return { ...refused(TEXTS.forbidden), final: true };
  }
  if (code !== "validation_error") {
    return actionRefusalOf(error, "lifecycle", {});
  }
  const fields = fieldErrors.map((each) => fieldOf(each, specs));
  const loose = fieldErrors.filter((_, index) => fields[index] === null);
  const placed = fields.filter((field) => field !== null);
  return refused(
    loose.length > 0 || placed.length === 0 ? looseText(loose) : TEXTS.notSaved,
    placed,
  );
}
