import {
  currentOrganization,
  json,
  problem,
} from "@/modules/tenancy/components/branches.test-helpers";
import type { OrganizationAction } from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";
import type { components } from "@/types/api";

import type { Integration } from "../hooks/useIntegrations";
import type { Provider } from "../hooks/useProviderCatalog";
import { fieldSpec } from "../lib/schema.test-helpers";
import { ALFA, CATALOG, CURRENT, LIST, MANAGERS, pathOf } from "./create-integration.test-helpers";
import { integration, management, pagedAnswer } from "./integrations.test-helpers";

// Fixtures of the detail of an integration and a fake BFF for it: the bodies follow the contract
// (specs/_contracts/openapi.yaml), as owner and admin receive them.
type Respond = (request: Request) => Response | Promise<Response>;
type TestResult = components["schemas"]["ConnectionTestResult"];

export const ID = crypto.randomUUID();
export const DETAIL = `${LIST}${ID}/`;
export const TEST = `${DETAIL}test-connection/`;
export const REGENERATE = `${DETAIL}webhook-key/regenerate/`;
export const CREDENTIALS = `${DETAIL}credentials/`;
export const DEACTIVATE = `${DETAIL}deactivate/`;
export const REACTIVATE = `${DETAIL}reactivate/`;
export const DISCONNECT = `${DETAIL}disconnect/`;

export const PROVIDER: Provider = {
  ...ALFA,
  fields: {
    ...ALFA.fields,
    configuration: [
      fieldSpec({ name: "legend", label: "Leyenda", required: false }),
      fieldSpec({ name: "notify", label: "Avisar", type: "boolean", required: false }),
    ],
  },
};

export function detail(changes: Partial<Integration> = {}): Integration {
  return integration({
    id: ID,
    name: "Mostrador",
    provider_code: ALFA.provider_code,
    provider_display_name: ALFA.display_name,
    management: management({
      account_id: "account-987",
      configuration: { legend: "Tienda", notify: false },
      credentials: {
        public_fields: { client_id: "cliente-1" },
        secret_fields: [{ name: "api_token", configured: true }],
        updated_at: "2026-12-02T12:00:00Z",
      },
    }),
    ...changes,
  });
}

export function testAnswer(changes: Partial<TestResult> = {}): Response {
  return json({
    connection_status: "connected",
    connection_reason: null,
    connection_checked_at: "2026-12-03T12:00:00Z",
    account_id: "account-987",
    ...changes,
  });
}

type Answers = Readonly<{
  shown?: Integration | Respond;
  test?: Respond;
  regenerate?: Respond;
  // Any other route, by `"<METHOD> <path>"`.
  routes?: Readonly<Record<string, Respond>>;
  allowed?: OrganizationAction[];
  catalog?: Respond;
}>;

export function detailBackend({
  shown = detail(),
  test,
  regenerate,
  routes = {},
  allowed = MANAGERS,
  catalog,
}: Answers) {
  return (request: Request): Response | Promise<Response> => {
    const route = `${request.method} ${pathOf(request)}`;
    if (Object.hasOwn(routes, route)) {
      return routes[route]!(request);
    }
    switch (route) {
      case `GET ${CURRENT}`:
        return json(currentOrganization(allowed));
      case `GET ${CATALOG}`:
        return catalog ? catalog(request) : json([PROVIDER]);
      case `GET ${DETAIL}`:
        return typeof shown === "function" ? shown(request) : json(shown);
      case `GET ${LIST}`:
        return pagedAnswer(request, [detail()]);
      case `POST ${TEST}`:
        return test ? test(request) : testAnswer();
      case `POST ${REGENERATE}`:
        return regenerate ? regenerate(request) : json({ webhook_route_key: "fake-new-route-key" });
      default:
        return problem(404, "not_found", "No encontrado");
    }
  };
}

// The `200` of replacing credentials or reactivating a disconnected one: the integration and the
// test that ran on saving (`IntegrationCreated`, `IntegrationReactivated`).
export function savedAnswer(
  result: "connected" | "connection_error" = "connected",
  reason: string | null = null,
  changes: Partial<Integration> = {},
): Response {
  return json({ ...detail(changes), connection_test: { result, reason } });
}
