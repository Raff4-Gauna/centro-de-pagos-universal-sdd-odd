import { ApiError } from "@/lib/problem";

// What the person reads about a connection or an operation with the provider, from the normalized
// `reason` of the backend (design.md §3.9, §4.2, §6.2, RN-INT-10, RN-INT-22): what happened and
// what to do, without technical details and without naming a provider. The reason itself is never
// shown. It covers the closed reasons of `connection_test_failed` and `provider_rejected` and the
// engine's ones a test stores as `connection_reason` (SPEC-03 design.md §3.7, §11.4). The contract
// keeps `connection_reason` as open text: a reason not listed reads as an answer not understood.
const NO_ANSWER = "El proveedor no respondió. Probá de nuevo en unos minutos.";
const NOT_UNDERSTOOD =
  "El proveedor dio una respuesta que no pudimos interpretar. Probá de nuevo más tarde.";
const CREDENTIALS =
  "El proveedor rechazó las credenciales. Revisá que estén completas, que sigan vigentes y que sean del ambiente de la integración.";

const REASONS: ReadonlyMap<string, string> = new Map([
  ["auth_invalid", CREDENTIALS],
  ["provider_auth_error", CREDENTIALS],
  [
    "provider_validation",
    "El proveedor no aceptó alguno de los datos. Revisá lo que cargaste y volvé a intentarlo.",
  ],
  [
    "provider_rejected",
    "El proveedor no aceptó la operación. Revisá en el panel del proveedor que la cuenta esté habilitada.",
  ],
  [
    "provider_not_found",
    "El proveedor no encontró la cuenta de esos datos. Revisá que sean de la cuenta y del ambiente correctos.",
  ],
  ["provider_unavailable", NO_ANSWER],
  ["timeout", NO_ANSWER],
  ["connection_failed", NO_ANSWER],
  [
    "provider_rate_limited",
    "El proveedor está recibiendo demasiadas consultas: esperá unos minutos antes de volver a probar.",
  ],
  ["response_unreadable", NOT_UNDERSTOOD],
  ["invalid_provider_response", NOT_UNDERSTOOD],
  ["provider_unknown", NOT_UNDERSTOOD],
  ["adapter_error", NOT_UNDERSTOOD],
  [
    "account_mismatch",
    "Las credenciales son de otra cuenta del proveedor. La integración sigue con su cuenta: usá las credenciales de esa cuenta.",
  ],
  [
    "account_already_connected",
    "Esa cuenta ya está conectada en el Hub. Para usar esta integración, cargá las credenciales de otra cuenta.",
  ],
  [
    "too_many_resources",
    "El proveedor tiene demasiados elementos para listarlos acá, así que no se puede importar uno. Podés crear uno nuevo.",
  ],
  [
    "pos_store_mismatch",
    "Esa caja del proveedor pertenece a otro local. Elegí una caja del local de este vínculo.",
  ],
]);
const UNKNOWN_REASON = "No pudimos interpretar el resultado de la prueba de conexión.";

export function connectionReasonText(reason: string | null): string {
  return REASONS.get(reason ?? "") ?? UNKNOWN_REASON;
}

// `400 connection_test_failed`: the provider refused and nothing was saved (design.md §6.2).
export function refusedConnectionText(reason: string | undefined): string {
  return `${connectionReasonText(reason ?? null)} No se guardó nada.`;
}

// Saved without a test that could answer (`connection_error`, RN-INT-22): only what happened. What
// to do is the screen's to say: it must not be sent again, and "try again" would read as that.
const UNTESTED: ReadonlyMap<string, string> = new Map([
  ["provider_unavailable", "El proveedor no respondió."],
  ["timeout", "El proveedor no respondió."],
  ["connection_failed", "El proveedor no respondió."],
  ["provider_rate_limited", "El proveedor está recibiendo demasiadas consultas."],
]);

export function untestedConnectionText(reason: string | null): string {
  return UNTESTED.get(reason ?? "") ?? "El proveedor dio una respuesta que no pudimos interpretar.";
}

const TEST_ERRORS: Readonly<Record<string, string>> = {
  account_mismatch: connectionReasonText("account_mismatch"),
  account_already_connected: connectionReasonText("account_already_connected"),
  conflict: "Las credenciales cambiaron mientras se probaba la conexión. Probá de nuevo.",
  invalid_transition:
    "La integración está desconectada: para probarla hay que volver a cargar sus credenciales.",
  organization_suspended: "La empresa está suspendida: no se puede probar la conexión.",
  forbidden: "No tenés permiso para probar la conexión de esta integración.",
};
const UNKNOWN_RESULT =
  "No pudimos saber el resultado de la prueba. Revisá el estado de la conexión o probá de nuevo.";

function waitText(seconds: number | null): string {
  const wait =
    seconds === null
      ? "Esperá unos segundos"
      : `Esperá ${seconds} ${seconds === 1 ? "segundo" : "segundos"}`;
  return `Hiciste muchas pruebas seguidas de esta integración. ${wait} antes de volver a probar.`;
}

// A failed `POST …/test-connection/` (design.md §4.4, §6.1, §6.3). Without an answer, or with a
// 5xx other than `organization_busy`, the test may have run: the result is unknown, not failed.
export function testErrorText(error: unknown): string {
  if (
    !(error instanceof ApiError) ||
    (error.code !== "organization_busy" && (error.status < 400 || error.status >= 500))
  ) {
    return UNKNOWN_RESULT;
  }
  if (error.status === 429) {
    return waitText(error.retryAfter);
  }
  return Object.hasOwn(TEST_ERRORS, error.code) ? TEST_ERRORS[error.code]! : error.title;
}
