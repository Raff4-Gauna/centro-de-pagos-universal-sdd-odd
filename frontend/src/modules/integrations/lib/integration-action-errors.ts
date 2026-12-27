import { ApiError, type ProblemFieldError } from "@/lib/problem";

import {
  connectionReasonText,
  FIELD_DATA_OUTDATED_TEXT,
  PROVIDER_NOT_REGISTERED_TEXT,
  refusedConnectionText,
} from "./connection-messages";
import { type FieldSpec, SCHEMA_FIELD_ERRORS } from "./schema-to-zod";
import { isUncertain } from "./uncertain";

// What a failed action on one integration says (RF-INT-04, RF-INT-06, design.md §6.1, §6.2):
// replacing its credentials, reactivating it (with a new set if it is disconnected), deactivating
// or disconnecting it. Every text is the UI's own, chosen by `code`, `reason` and the name of a
// field the schema declares: never the `detail`, a message or the `reason` of the answer. Only the
// fixed `title` of a code without a text here is shown.
//
// Without an answer, with a 5xx other than `organization_busy` or with an answer out of the
// contract, the action may have been done: it is "uncertain", never a failure nor a success. A
// `conflict` or `invalid_transition` after that is most likely the first try that went through, so
// it does not invite to repeat it. `final`: trying again from this dialog cannot work.
export type ActionKind = "replace" | "reactivate" | "lifecycle";
// `name` is the field's own name in the schema; the backend calls it `credentials.<name>`.
export type ActionField = Readonly<{ name: string; message: string }>;
export type ActionRefusal = Readonly<{
  message: string;
  fields: readonly ActionField[];
  final: boolean;
  uncertain: boolean;
}>;

// The texts of `409 field_data_outdated` (AC-INT-49, Q-457 a)) and `409 provider_not_registered`
// (AC-INT-51, Q-422 a)), design.md §3.9, are defined once in connection-messages.ts, the module
// every error helper here already builds on (defining them here would make an import cycle with
// it), and given to the other screens from here.
export { FIELD_DATA_OUTDATED_TEXT, PROVIDER_NOT_REGISTERED_TEXT };

export const ACTION_ERROR_TEXTS = {
  forbidden: "No tenés permiso para cambiar esta integración. No cambió nada.",
  organization_suspended: "La empresa está suspendida: no se pueden cambiar sus integraciones.",
  not_found: "La integración ya no existe.",
  invalid_transition:
    "La integración cambió de estado mientras tanto. Cerrá esta ventana y revisá su estado.",
  conflict:
    "La integración cambió mientras se probaban las credenciales. Cargalas de nuevo y volvé a intentarlo.",
  pending_charges:
    "Tiene cobros pendientes: no se puede desconectar hasta que terminen. No cambió nada.",
  account_mismatch: `${connectionReasonText("account_mismatch")} No se guardó nada.`,
  account_already_connected: "Esa cuenta ya está conectada en el Hub. No se guardó nada.",
  nameTaken:
    "Ya hay otra integración activa con el mismo nombre: no se puede reactivar así. No cambió nada.",
  tooLarge: "Los datos cargados superan el tamaño permitido. Acortalos y volvé a intentarlo.",
  schemaChanged: "Los datos que pide el proveedor cambiaron. Cerrá esta ventana y volvé a abrirla.",
  invalid: "Hay datos que no se aceptan. Revisalos y volvé a intentarlo.",
  uncertain: {
    replace:
      "No pudimos confirmar si las credenciales se reemplazaron. Antes de volver a intentarlo, revisá en el detalle cuándo se actualizaron.",
    reactivate:
      "No pudimos confirmar si la integración se reactivó. Antes de volver a intentarlo, revisá su estado en el detalle.",
    lifecycle:
      "No pudimos confirmar si el cambio se hizo. Antes de volver a intentarlo, revisá el estado de la integración.",
  },
  maybeDone: {
    replace:
      "Puede que las credenciales ya se hayan guardado con el intento anterior. Cerrá esta ventana y revisá el detalle antes de volver a cargarlas.",
    reactivate:
      "Puede que la integración ya se haya reactivado con el intento anterior. Cerrá esta ventana y revisá su estado.",
    lifecycle:
      "Puede que el cambio ya se haya hecho con el intento anterior. Cerrá esta ventana y revisá el estado de la integración.",
  },
} as const;

const TEXTS = ACTION_ERROR_TEXTS;
const FINAL_CODES: ReadonlySet<string> = new Set([
  "forbidden",
  "organization_suspended",
  "organization_not_found",
  "not_found",
  "invalid_transition",
  "field_data_outdated",
  "provider_not_registered",
]);
const CODE_TEXTS: Readonly<Record<string, string>> = {
  forbidden: TEXTS.forbidden,
  organization_suspended: TEXTS.organization_suspended,
  not_found: TEXTS.not_found,
  invalid_transition: TEXTS.invalid_transition,
  conflict: TEXTS.conflict,
  pending_charges: TEXTS.pending_charges,
  account_mismatch: TEXTS.account_mismatch,
  account_already_connected: TEXTS.account_already_connected,
  field_data_outdated: FIELD_DATA_OUTDATED_TEXT,
  provider_not_registered: PROVIDER_NOT_REGISTERED_TEXT,
};

function refusal(
  message: string,
  final = false,
  fields: readonly ActionField[] = [],
): ActionRefusal {
  return { message, fields, final, uncertain: false };
}

function fieldOf(specs: readonly FieldSpec[], { field, code }: ProblemFieldError) {
  const [section, name] = field.split(".", 2);
  const spec = section === "credentials" ? specs.find((each) => each.name === name) : undefined;
  if (spec === undefined) {
    return null;
  }
  const message =
    code === "required"
      ? SCHEMA_FIELD_ERRORS.required(spec.label)
      : SCHEMA_FIELD_ERRORS.invalid(spec.label);
  return { name: spec.name, message };
}

function invalid(errors: readonly ProblemFieldError[], specs: readonly FieldSpec[]): ActionRefusal {
  if (errors.some(({ field, code }) => field === "name" && code === "taken")) {
    return refusal(TEXTS.nameTaken, true);
  }
  const fields: ActionField[] = [];
  let loose: string | null = null;
  for (const error of errors) {
    const field = fieldOf(specs, error);
    if (field === null) {
      loose ??= error.code === "too_large" ? TEXTS.tooLarge : null;
      loose ??= error.code === "unknown_field" ? TEXTS.schemaChanged : TEXTS.invalid;
    } else if (!fields.some(({ name }) => name === field.name)) {
      fields.push(field);
    }
  }
  return refusal(loose ?? TEXTS.invalid, false, fields);
}

// `afterUncertain`: an earlier try of this same dialog got an uncertain answer.
export function actionRefusalOf(
  error: unknown,
  kind: ActionKind,
  {
    afterUncertain = false,
    specs = [],
  }: { afterUncertain?: boolean; specs?: readonly FieldSpec[] },
): ActionRefusal {
  if (isUncertain(error)) {
    return { message: TEXTS.uncertain[kind], fields: [], final: false, uncertain: true };
  }
  const { code, status, title, reason, fieldErrors } = error as ApiError;
  if (afterUncertain && (code === "conflict" || code === "invalid_transition")) {
    return refusal(TEXTS.maybeDone[kind], true);
  }
  if (code === "validation_error") {
    return invalid(fieldErrors, specs);
  }
  if (code === "connection_test_failed") {
    return refusal(refusedConnectionText(reason));
  }
  const final = FINAL_CODES.has(code) || status === 401;
  return refusal(Object.hasOwn(CODE_TEXTS, code) ? CODE_TEXTS[code]! : title, final);
}
