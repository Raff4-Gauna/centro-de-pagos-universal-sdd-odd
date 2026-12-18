// Where the integrations live in Configuración (design.md §3.9).
export const INTEGRATIONS_PATH = "/configuracion/integraciones";

export function integrationPath(integrationId: string): string {
  return `${INTEGRATIONS_PATH}/${encodeURIComponent(integrationId)}`;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// The backend's routes take only a UUID (design.md §7): anything else in the address is no
// integration, and is never put in a request path.
export function isIntegrationId(value: string): boolean {
  return UUID.test(value);
}
