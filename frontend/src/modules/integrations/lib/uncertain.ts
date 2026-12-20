import { ApiError } from "@/lib/problem";

// The request may have arrived even if its answer did not: no network, a 5xx (the BFF's timeout
// among them) or an answer that is not the contract's. It is neither done nor failed, so it is
// shown as a warning. `organization_busy` is the one 5xx that assures nothing was written.
export function isUncertain(error: unknown): boolean {
  return (
    !(error instanceof ApiError) ||
    (error.code !== "organization_busy" && (error.status < 400 || error.status >= 500))
  );
}
