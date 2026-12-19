// Where the branches live in Configuración (design.md §3.9).
export const BRANCHES_PATH = "/configuracion/sucursales";

export function branchPath(branchId: string): string {
  return `${BRANCHES_PATH}/${encodeURIComponent(branchId)}`;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// The backend's routes take only a UUID: anything else in the address is no branch, and is never
// put in a request path.
export function isBranchId(value: string): boolean {
  return UUID.test(value);
}
