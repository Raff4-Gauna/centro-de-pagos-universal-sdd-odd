// What the person reads about a connection test, from the normalized `reason` of the backend
// (design.md §3.9, RN-INT-10, RN-INT-22): what happened and what to do, without technical details
// and without naming a provider. The reason itself is never shown.

// `400 connection_test_failed`: the provider refused and nothing was saved (design.md §6.2).
const REFUSED: ReadonlyMap<string, string> = new Map([
  [
    "auth_invalid",
    "El proveedor rechazó las credenciales. Revisá que estén completas, que sigan vigentes y que sean del ambiente que elegiste.",
  ],
  [
    "provider_validation",
    "El proveedor no aceptó alguno de los datos. Revisá lo que cargaste y volvé a intentarlo.",
  ],
  [
    "provider_rejected",
    "El proveedor no aceptó la conexión. Revisá en el panel del proveedor que la cuenta esté habilitada.",
  ],
  [
    "provider_not_found",
    "El proveedor no encontró la cuenta de esos datos. Revisá que sean de la cuenta y del ambiente correctos.",
  ],
]);
const REFUSED_OTHER = "La prueba de conexión falló. Revisá los datos y volvé a intentarlo.";
const NOTHING_SAVED = "No se guardó nada.";

export function refusedConnectionText(reason: string | undefined): string {
  return `${REFUSED.get(reason ?? "") ?? REFUSED_OTHER} ${NOTHING_SAVED}`;
}

// Saved without a test that could answer (`connection_error`): the reasons of the engine's
// taxonomy that leave it unknown. The contract keeps them as open text: a new one reads as the last.
const NO_ANSWER = "El proveedor no respondió.";
const UNTESTED: ReadonlyMap<string, string> = new Map([
  ["provider_unavailable", NO_ANSWER],
  ["timeout", NO_ANSWER],
  ["connection_failed", NO_ANSWER],
  [
    "provider_rate_limited",
    "El proveedor está recibiendo demasiadas consultas: esperá unos minutos antes de volver a probar.",
  ],
]);
const UNTESTED_OTHER = "El proveedor dio una respuesta que no pudimos interpretar.";

export function untestedConnectionText(reason: string | null): string {
  return UNTESTED.get(reason ?? "") ?? UNTESTED_OTHER;
}
