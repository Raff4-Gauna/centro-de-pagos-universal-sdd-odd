import { json } from "@/modules/tenancy/components/branches.test-helpers";
import type { components } from "@/types/api";

import type { Integration } from "../hooks/useIntegrations";

// Fixtures of the tests of Configuración → Integraciones: the bodies follow the contract
// (specs/_contracts/openapi.yaml), as an owner or an admin receives them (with `management`).
export type IntegrationManagement = components["schemas"]["IntegrationManagement"];

export function management(changes: Partial<IntegrationManagement> = {}): IntegrationManagement {
  return {
    connection_reason: null,
    connection_checked_at: "2026-12-01T15:30:00Z",
    account_id: "account-1",
    account_unconfirmed: false,
    configuration: {},
    credentials: null,
    webhook_route_key: "fake-route-key",
    disconnect_blocked_reason: null,
    created_at: "2026-11-30T12:00:00Z",
    created_by_id: "person-1",
    deactivated_at: null,
    disconnected_at: null,
    ...changes,
  };
}

let nextId = 0;
export function integration(changes: Partial<Integration> = {}): Integration {
  nextId += 1;
  return {
    id: `integration-${nextId}`,
    name: "Mostrador",
    provider_code: "fake",
    provider_display_name: "Proveedor de prueba",
    environment: "production",
    status: "active",
    connection_status: "connected",
    capabilities: ["qr_payment"],
    provider_available: true,
    allowed_actions: ["integration.update", "integration.test_connection"],
    management: management(),
    ...changes,
  };
}

// One page per item, filtered as `?status=` asks: a screen that reads only the first page fails.
export function pagedAnswer(request: Request, integrations: readonly Integration[]): Response {
  const query = new URL(request.url).searchParams;
  const status = query.get("status");
  const page = Number(query.get("page") ?? "1");
  const shown = integrations.filter((item) => status === null || item.status === status);
  return json({
    count: shown.length,
    next: page < shown.length ? `/api/integrations/?page=${page + 1}` : null,
    previous: null,
    results: shown.slice(page - 1, page),
  });
}
