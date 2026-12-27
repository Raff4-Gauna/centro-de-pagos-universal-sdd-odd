import { ApiError, type ProblemFieldError } from "@/lib/problem";

import { connectionReasonText } from "./connection-messages";
import {
  type ActionField,
  type ActionRefusal,
  FIELD_DATA_OUTDATED_TEXT,
  PROVIDER_NOT_REGISTERED_TEXT,
} from "./integration-action-errors";
import { type FieldSpec, SCHEMA_FIELD_ERRORS } from "./schema-to-zod";
import { isUncertain } from "./uncertain";

// What a failed request about a link says (RF-INT-10, RN-INT-23, design.md §4.6, §6.1, §6.2): making
// it, deactivating or reactivating it, and listing the provider's stores. As in
// integration-action-errors.ts, every text is the UI's own, chosen by `code`, `reason` and the name
// of a field the schema declares; only the fixed `title` of a code without a text here is shown.
//
// An answer that does not come, a 5xx or one out of the contract is "uncertain": neither failed nor
// done, and a `conflict` or `invalid_transition` after it does not invite to repeat. Two 503 are
// not: `organization_busy`, and `provider_unavailable`, with which the contract assures that no link
// was saved (repeating a create does not duplicate the store).
export type LinkActionKind = "create" | "lifecycle";

const AUTH =
  "El proveedor rechazó las credenciales de la integración. Hay que revisarlas en su detalle.";

export const LINK_ERROR_TEXTS = {
  forbidden: "No tenés permiso para cambiar los vínculos de la sucursal. No cambió nada.",
  organization_suspended: "La empresa está suspendida: no se pueden cambiar sus vínculos.",
  not_found: "Lo que querías cambiar ya no existe. Cerrá esta ventana y revisá la sucursal.",
  invalid_transition:
    "El vínculo cambió de estado mientras tanto. Cerrá esta ventana y revisá su estado.",
  conflict:
    "La sucursal ya tiene un vínculo con esa integración, o ese local ya está en otro vínculo. Revisá los vínculos, también los desactivados. No se guardó nada.",
  provider_unavailable:
    "El proveedor no respondió o su respuesta no fue clara, así que el vínculo no se guardó. Podés volver a intentarlo en unos minutos: no se duplica el local.",
  modeGone:
    "El proveedor ya no admite vincular de esa forma. Cerrá esta ventana y volvé a empezar. No se guardó nada.",
  branchName:
    "El nombre de la sucursal no tiene ningún carácter que el proveedor admita. Cambialo y volvé a vincularla. No se guardó nada.",
  inactive: {
    integration_inactive:
      "La integración no está activa: hay que reactivarla antes de vincularla. No se guardó nada.",
    branch_inactive:
      "La sucursal está inactiva: hay que reactivarla antes de vincularla. No se guardó nada.",
  },
  inactiveUnknown:
    "La sucursal o la integración no está activa: no se pueden vincular. No se guardó nada.",
  rejected: {
    auth_invalid: AUTH,
    provider_validation: "El proveedor no aceptó alguno de los datos. Revisá lo que cargaste.",
    provider_rejected:
      "El proveedor no aceptó la operación. Revisá en su panel que la cuenta esté habilitada.",
    provider_not_found: "El proveedor no encontró lo que se le pidió en la cuenta.",
    too_many_resources: connectionReasonText("too_many_resources"),
  },
  rejectedUnknown: "El proveedor no aceptó la operación.",
  notSaved: "No se guardó nada.",
  reference: "Esa referencia no se acepta. Revisala o elegí otra.",
  tooLarge: "Los datos cargados superan el tamaño permitido. Acortalos y volvé a intentarlo.",
  schemaChanged: "Los datos que pide el proveedor cambiaron. Cerrá esta ventana y volvé a abrirla.",
  invalid: "Hay datos que no se aceptan. Revisalos y volvé a intentarlo.",
  uncertain: {
    create:
      "No pudimos confirmar si el vínculo se creó. Antes de volver a intentarlo, fijate si ya aparece en la sucursal.",
    lifecycle:
      "No pudimos confirmar si el cambio se hizo. Antes de volver a intentarlo, revisá el estado del vínculo.",
  },
  maybeDone: {
    create:
      "Puede que el vínculo ya se haya creado con el intento anterior. Cerrá esta ventana y revisá los vínculos de la sucursal.",
    lifecycle:
      "Puede que el cambio ya se haya hecho con el intento anterior. Cerrá esta ventana y revisá el estado del vínculo.",
  },
  wait: (seconds: number | null) => {
    const unit = seconds === 1 ? "segundo" : "segundos";
    const time = seconds === null ? "unos segundos" : `${seconds} ${unit}`;
    return `Se pidió muchas veces la lista de esta integración. Esperá ${time} antes de volver a buscar.`;
  },
  lookup: "No se pudo traer la lista de locales. Volvé a buscarla.",
  lookupUnavailable: "El proveedor no respondió. Volvé a buscar los locales en unos minutos.",
  lookupForbidden: "No tenés permiso para ver los locales de esta integración.",
} as const;

const TEXTS = LINK_ERROR_TEXTS;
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
  provider_unavailable: TEXTS.provider_unavailable,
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

function textOf(
  texts: Readonly<Record<string, string>>,
  reason: string | undefined,
  unknown: string,
): string {
  return reason !== undefined && Object.hasOwn(texts, reason) ? texts[reason]! : unknown;
}

const rejectedText = (reason: string | undefined) =>
  textOf(TEXTS.rejected, reason, TEXTS.rejectedUnknown);

// The names are the form's, and the backend's: `store_ref` and `data.<name>`.
function fieldOf(specs: readonly FieldSpec[], { field, code }: ProblemFieldError) {
  if (field === "store_ref") {
    return { name: field, message: TEXTS.reference };
  }
  const spec = specs.find(({ name }) => field === `data.${name}`);
  if (spec === undefined) {
    return null;
  }
  const { required, invalid } = SCHEMA_FIELD_ERRORS;
  return { name: field, message: (code === "required" ? required : invalid)(spec.label) };
}

function invalidRefusal(
  errors: readonly ProblemFieldError[],
  specs: readonly FieldSpec[],
): ActionRefusal {
  if (errors.some(({ field }) => field === "store_mode")) {
    return refusal(TEXTS.modeGone, true);
  }
  if (errors.some(({ field }) => field === "branch_id")) {
    return refusal(TEXTS.branchName, true); // Q-441 a)
  }
  const placed = errors.map((error) => ({ error, field: fieldOf(specs, error) }));
  const loose = placed.filter(({ field }) => field === null).map(({ error }) => error.code);
  if (loose.includes("unknown_field")) {
    return refusal(TEXTS.schemaChanged, true);
  }
  const fields = placed.flatMap(({ field }) => (field === null ? [] : [field]));
  return refusal(loose.includes("too_large") ? TEXTS.tooLarge : TEXTS.invalid, false, fields);
}

// `afterUncertain`: an earlier try of this same dialog got an uncertain answer.
export function linkRefusalOf(
  error: unknown,
  kind: LinkActionKind,
  {
    afterUncertain = false,
    specs = [],
  }: { afterUncertain?: boolean; specs?: readonly FieldSpec[] },
): ActionRefusal {
  const unavailable = error instanceof ApiError && error.code === "provider_unavailable";
  if (isUncertain(error) && !unavailable) {
    return { message: TEXTS.uncertain[kind], fields: [], final: false, uncertain: true };
  }
  const { code, status, title, reason, fieldErrors } = error as ApiError;
  if (afterUncertain && (code === "conflict" || code === "invalid_transition")) {
    return refusal(TEXTS.maybeDone[kind], true);
  }
  switch (code) {
    case "validation_error":
      return invalidRefusal(fieldErrors, specs);
    case "provider_rejected":
      return refusal(`${rejectedText(reason)} ${TEXTS.notSaved}`);
    case "resource_inactive":
      return refusal(textOf(TEXTS.inactive, reason, TEXTS.inactiveUnknown), true);
    case "capability_not_supported":
      return refusal(TEXTS.modeGone, true);
    default:
      return refusal(textOf(CODE_TEXTS, code, title), FINAL_CODES.has(code) || status === 401);
  }
}

// What differs between the two provider lookups: the stores of a link and the points of sale of a
// cash register. The rest of their rules are the same.
export type LookupTexts = Readonly<{
  lookup: string;
  lookupUnavailable: string;
  lookupForbidden: string;
  modeGone: string;
  inactive: Readonly<{ integration_inactive: string }>;
  rejected: Readonly<Record<string, string>>;
}>;

// A failed `GET …/provider-stores/` or `GET …/provider-pos/`: it only reads, so there is nothing
// uncertain about it.
export function lookupErrorText(error: unknown, texts: LookupTexts): string {
  if (!(error instanceof ApiError)) {
    return texts.lookup;
  }
  if (error.status === 429) {
    return TEXTS.wait(error.retryAfter);
  }
  switch (error.code) {
    case "provider_rejected":
      return textOf(texts.rejected, error.reason, TEXTS.rejectedUnknown);
    case "integration_without_credentials":
      return texts.inactive.integration_inactive;
    case "capability_not_supported":
      return texts.modeGone;
    case "provider_unavailable":
      return texts.lookupUnavailable;
    case "field_data_outdated":
      return FIELD_DATA_OUTDATED_TEXT;
    case "provider_not_registered":
      return PROVIDER_NOT_REGISTERED_TEXT;
    case "forbidden":
      return texts.lookupForbidden;
    default:
      return texts.lookup;
  }
}
