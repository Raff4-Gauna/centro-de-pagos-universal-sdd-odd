import { ApiError, type ProblemFieldError } from "@/lib/problem";

import type { RegisterMode } from "../hooks/useCashRegisters";
import { LINK_ERROR_TEXTS } from "./branch-link-errors";
import { connectionReasonText } from "./connection-messages";
import {
  type ActionField,
  type ActionRefusal,
  FIELD_DATA_OUTDATED_TEXT,
} from "./integration-action-errors";
import { isUncertain } from "./uncertain";

// What a failed request about a cash register says (RF-INT-09, RN-INT-12, design.md §4.6, §6.1,
// §6.2), with the rules of branch-link-errors.ts: the UI's own texts, chosen by `code`, `reason` and
// field; only the fixed `title` of a code without a text here is shown.
//
// `409 conflict` on creating is one code for two cases, told apart only by the `detail`, which is
// not shown: the name is another active register's, or the point of sale is already in another one.
// The second includes a register that was renamed or deactivated: it keeps the point of sale it was
// born with, so its first name is not free. The text of each mode says both.
export type RegisterActionKind = "create" | "update" | "lifecycle";

const SAME_POS = "ya está en otra caja, aunque esté inactiva o haya cambiado de nombre";
const NAME_USED = "Ya hay otra caja activa con ese nombre";
const { rejected } = LINK_ERROR_TEXTS;

export const REGISTER_ERROR_TEXTS = {
  forbidden: "No tenés permiso para cambiar las cajas de la sucursal. No cambió nada.",
  organization_suspended: "La empresa está suspendida: no se pueden cambiar sus cajas.",
  not_found: "Lo que querías cambiar ya no existe. Cerrá esta ventana y revisá la sucursal.",
  invalid_transition:
    "La caja cambió de estado mientras tanto. Cerrá esta ventana y revisá su estado.",
  conflict: {
    create: `${NAME_USED}, o el punto de venta de ese nombre ${SAME_POS}. Elegí otro nombre. No se guardó nada.`,
    import: `${NAME_USED}, o ese punto de venta ${SAME_POS}. Cambiá el nombre o elegí otro punto de venta. No se guardó nada.`,
    manual: `${NAME_USED}, o esa referencia ${SAME_POS}. Revisá el nombre y la referencia. No se guardó nada.`,
  },
  nameTaken: `${NAME_USED} en esta sucursal y esta integración. Elegí otro.`,
  nameTakenReactivating: `${NAME_USED}: cambiale el nombre a una de las dos y volvé a reactivarla. No cambió nada.`,
  nameInvalid: "Ese nombre no se acepta. Usá hasta 120 caracteres, con algún carácter visible.",
  reference: "Esa referencia no se acepta. Revisala o elegí otra.",
  invalid: "Hay datos que no se aceptan. Revisalos y volvé a intentarlo.",
  provider_unavailable:
    "El proveedor no respondió o su respuesta no fue clara, así que la caja no se guardó. Podés volver a intentarlo en unos minutos: no se duplica el punto de venta.",
  modeGone:
    "El proveedor no admite esa opción para esta sucursal, o el vínculo no tiene un local en el proveedor. Cerrá esta ventana y revisá el vínculo. No se guardó nada.",
  linkRequired:
    "La sucursal no tiene un vínculo activo con esa integración. Cerrá esta ventana y revisá el vínculo. No se guardó nada.",
  inactive: {
    integration_inactive:
      "La integración no está activa: hay que reactivarla antes de sumarle cajas. No se guardó nada.",
    branch_inactive:
      "La sucursal está inactiva: hay que reactivarla antes de sumarle cajas. No se guardó nada.",
  },
  inactiveUnknown:
    "La sucursal o la integración no está activa: no se le pueden sumar cajas. No se guardó nada.",
  rejected: {
    auth_invalid: rejected.auth_invalid,
    provider_validation: rejected.provider_validation,
    provider_rejected: rejected.provider_rejected,
    provider_not_found: rejected.provider_not_found,
    // Not the common text: it offers to create one, which may be what was tried.
    too_many_resources:
      "El local tiene demasiados puntos de venta en el proveedor para revisarlos.",
    pos_store_mismatch: connectionReasonText("pos_store_mismatch"),
  },
  rejectedUnknown: LINK_ERROR_TEXTS.rejectedUnknown,
  notSaved: LINK_ERROR_TEXTS.notSaved,
  uncertain: {
    create:
      "No pudimos confirmar si la caja se creó. Antes de volver a intentarlo, fijate si ya aparece en el vínculo.",
    update:
      "No pudimos confirmar si el nombre cambió. Antes de volver a intentarlo, revisá el nombre de la caja.",
    lifecycle:
      "No pudimos confirmar si el cambio se hizo. Antes de volver a intentarlo, revisá el estado de la caja.",
  },
  maybeDone: {
    create:
      "Puede que la caja ya se haya creado con el intento anterior. Cerrá esta ventana y revisá las cajas del vínculo.",
    lifecycle:
      "Puede que el cambio ya se haya hecho con el intento anterior. Cerrá esta ventana y revisá el estado de la caja.",
  },
  wait: LINK_ERROR_TEXTS.wait,
  lookup: "No se pudo traer la lista de puntos de venta. Volvé a buscarla.",
  lookupUnavailable:
    "El proveedor no respondió. Volvé a buscar los puntos de venta en unos minutos.",
  lookupForbidden: "No tenés permiso para ver los puntos de venta de esta integración.",
} as const;

const TEXTS = REGISTER_ERROR_TEXTS;
const FINAL_CODES: ReadonlySet<string> = new Set([
  "forbidden",
  "organization_suspended",
  "organization_not_found",
  "not_found",
  "invalid_transition",
  "field_data_outdated",
]);
const CODE_TEXTS: Readonly<Record<string, string>> = {
  forbidden: TEXTS.forbidden,
  organization_suspended: TEXTS.organization_suspended,
  not_found: TEXTS.not_found,
  invalid_transition: TEXTS.invalid_transition,
  provider_unavailable: TEXTS.provider_unavailable,
  field_data_outdated: FIELD_DATA_OUTDATED_TEXT,
};
const FIELD_TEXTS: Readonly<Record<string, string>> = {
  name: TEXTS.nameInvalid,
  provider_ref: TEXTS.reference,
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

// The names are the form's, and the backend's.
function invalidRefusal(errors: readonly ProblemFieldError[]): ActionRefusal {
  if (errors.some(({ field, code }) => field === "name" && code === "taken")) {
    return refusal(TEXTS.nameTakenReactivating, true);
  }
  if (errors.some(({ field }) => field === "mode")) {
    return refusal(TEXTS.modeGone, true); // Q-438 a), Q-442 a)
  }
  const fields = errors.flatMap(({ field }) =>
    Object.hasOwn(FIELD_TEXTS, field) ? [{ name: field, message: FIELD_TEXTS[field]! }] : [],
  );
  return refusal(TEXTS.invalid, false, fields);
}

type Context = Readonly<{
  // The one a creation was sent with.
  mode?: RegisterMode;
  // An earlier try of this same dialog got an uncertain answer.
  afterUncertain?: boolean;
}>;

export function registerRefusalOf(
  error: unknown,
  kind: RegisterActionKind,
  { mode = "create", afterUncertain = false }: Context = {},
): ActionRefusal {
  // With this 503 the contract assures that nothing was saved.
  const unavailable = error instanceof ApiError && error.code === "provider_unavailable";
  if (isUncertain(error) && !unavailable) {
    return { message: TEXTS.uncertain[kind], fields: [], final: false, uncertain: true };
  }
  const { code, status, title, reason, fieldErrors } = error as ApiError;
  // Renaming twice to the same name is the same change, so its conflict is always another one's.
  if (kind === "update" && code === "conflict") {
    return refusal(TEXTS.nameTaken, false, [{ name: "name", message: TEXTS.nameTaken }]);
  }
  if (
    kind !== "update" &&
    afterUncertain &&
    (code === "conflict" || code === "invalid_transition")
  ) {
    return refusal(TEXTS.maybeDone[kind], true);
  }
  switch (code) {
    case "validation_error":
      return invalidRefusal(fieldErrors);
    case "conflict":
      return refusal(TEXTS.conflict[mode]);
    case "provider_rejected":
      return refusal(`${textOf(TEXTS.rejected, reason, TEXTS.rejectedUnknown)} ${TEXTS.notSaved}`);
    case "resource_inactive":
      return refusal(textOf(TEXTS.inactive, reason, TEXTS.inactiveUnknown), true);
    case "branch_link_required":
      return refusal(TEXTS.linkRequired, true);
    case "capability_not_supported":
      return refusal(TEXTS.modeGone, true);
    default:
      return refusal(textOf(CODE_TEXTS, code, title), FINAL_CODES.has(code) || status === 401);
  }
}

// A failed `GET …/provider-pos/`: it only reads, so there is nothing uncertain about it.
export function posLookupErrorText(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return TEXTS.lookup;
  }
  if (error.status === 429) {
    return TEXTS.wait(error.retryAfter);
  }
  switch (error.code) {
    case "provider_rejected":
      return error.reason === "too_many_resources"
        ? connectionReasonText(error.reason)
        : textOf(TEXTS.rejected, error.reason, TEXTS.rejectedUnknown);
    case "integration_without_credentials":
      return TEXTS.inactive.integration_inactive;
    case "capability_not_supported":
      return TEXTS.modeGone;
    case "provider_unavailable":
      return TEXTS.lookupUnavailable;
    case "field_data_outdated":
      return FIELD_DATA_OUTDATED_TEXT;
    case "forbidden":
      return TEXTS.lookupForbidden;
    default:
      return TEXTS.lookup;
  }
}
