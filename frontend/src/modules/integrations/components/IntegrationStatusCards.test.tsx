import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ORGANIZATION_HEADER } from "@/lib/api-client";
import { json, problem } from "@/modules/tenancy/components/branches.test-helpers";
import {
  ACME,
  activeOrganizationResult,
  BETA,
} from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { type Integration, INTEGRATIONS_PAGE_SIZE } from "../hooks/useIntegrations";
import { CAPABILITY_LABELS } from "../lib/integration-labels";
import {
  IntegrationStatusCards,
  STATUS_CARDS_SKELETONS,
  STATUS_CARDS_TEXTS,
} from "./IntegrationStatusCards";

// The cards talk to a fake BFF through the real api-client: what is checked is what goes on the
// wire (path, company header, pages) and what the screen shows from the contract's answers.
type Respond = (request: Request) => Response | Promise<Response>;
const network = vi.hoisted(() => ({
  respond: (() => new Response(null, { status: 500 })) as Respond,
  requests: [] as Request[],
}));

vi.mock("@/modules/tenancy/context/ActiveOrgProvider", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/modules/tenancy/context/ActiveOrgProvider")>()),
  useActiveOrganization: vi.fn(),
}));
vi.mock("@/lib/api-client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api-client")>();
  const { BrowserRequest } = await import("@/modules/tenancy/components/branches.test-helpers");
  return {
    ...actual,
    apiClient: actual.createApiClient({
      Request: BrowserRequest,
      onSessionExpired: () => undefined,
      onOrganizationError: () => undefined,
      fetch: async (request: Request) => {
        network.requests.push(request.clone());
        return network.respond(request);
      },
    }),
  };
});

// The summary of RN-INT-20, as an operator or a viewer receives it: without `management`.
let nextId = 0;
function integration(changes: Partial<Integration> = {}): Integration {
  nextId += 1;
  return {
    id: `integration-${nextId}`,
    name: "Mostrador",
    provider_code: "fake",
    provider_display_name: "Proveedor de prueba",
    environment: "production",
    status: "active",
    connection_status: "connected",
    capabilities: ["qr_payment", "refund"],
    provider_available: true,
    allowed_actions: [],
    ...changes,
  };
}

function page(results: Integration[], count = results.length, next: string | null = null) {
  return json({ count, next, previous: null, results });
}

function newQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function cards(queryClient = newQueryClient()) {
  return (
    <QueryClientProvider client={queryClient}>
      <IntegrationStatusCards />
    </QueryClientProvider>
  );
}

async function cardOf(name: string): Promise<HTMLElement> {
  return (await screen.findByRole("heading", { level: 3, name })).closest("li")!;
}

function fieldOf(card: HTMLElement, label: string): HTMLElement {
  return within(card).getByText(label, { selector: "dt" }).nextElementSibling as HTMLElement;
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  network.requests.length = 0;
  network.respond = () => new Response(null, { status: 500 });
});

describe("IntegrationStatusCards (RF-INT-03, RN-INT-20, spec §14 Inicio)", () => {
  it("test_RN_INT_20_card_shows_the_summary_without_management", async () => {
    network.respond = () => page([integration()]);
    render(cards());

    const card = await cardOf("Mostrador");
    expect(screen.getByRole("listitem", { name: "Mostrador" })).toBe(card);
    expect(card).toHaveTextContent("Proveedor de prueba · Producción");
    expect(fieldOf(card, STATUS_CARDS_TEXTS.status)).toHaveTextContent(/^Activa$/);
    expect(fieldOf(card, STATUS_CARDS_TEXTS.connection)).toHaveTextContent(/^Conectada$/);
    const capabilities = fieldOf(card, STATUS_CARDS_TEXTS.capabilities);
    expect(within(capabilities).getByText(CAPABILITY_LABELS.qr_payment)).toBeVisible();
    expect(within(capabilities).getByText(CAPABILITY_LABELS.refund)).toBeVisible();
    expect(capabilities.children).toHaveLength(2);
    expect(within(card).queryByText(STATUS_CARDS_TEXTS.providerUnavailable)).toBeNull();

    const [request] = network.requests;
    expect(new URL(request!.url).pathname).toBe("/api/integrations/");
    expect(request!.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
  });

  it("test_RN_INT_20_owner_sees_the_same_summary_and_no_action", async () => {
    network.respond = () =>
      page([
        integration({
          allowed_actions: ["integration.update", "integration.test_connection"],
          management: {
            connection_reason: "auth_invalid",
            connection_checked_at: "2026-12-01T12:00:00Z",
            account_id: "account-visible-in-detail",
            account_unconfirmed: true,
            configuration: { setting: "configuration-value" },
            credentials: null,
            webhook_route_key: "fake-route-key",
            disconnect_blocked_reason: null,
            created_at: "2026-12-01T12:00:00Z",
            created_by_id: "person-1",
            deactivated_at: null,
            disconnected_at: null,
          },
        }),
      ]);
    render(cards());

    const card = await cardOf("Mostrador");
    for (const hidden of [
      "auth_invalid",
      "account-visible-in-detail",
      "configuration-value",
      "fake-route-key",
    ]) {
      expect(card.outerHTML).not.toContain(hidden);
    }
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it.each([
    ["unverified", "Sin verificar"],
    ["connected", "Conectada"],
    ["connection_error", "Error de conexión"],
    ["credentials_invalid", "Credenciales inválidas"],
  ] as const)("test_RN_INT_21_connection_%s_is_a_text", async (connection_status, text) => {
    network.respond = () => page([integration({ connection_status })]);
    render(cards());

    const field = fieldOf(await cardOf("Mostrador"), STATUS_CARDS_TEXTS.connection);
    expect(within(field).getByText(text)).toBeVisible();
  });

  it("test_Q_445_shows_active_and_inactive_but_not_disconnected", async () => {
    network.respond = () =>
      page([
        integration({ name: "Baja", status: "disconnected", connection_status: "unverified" }),
        integration({ name: "Vieja", status: "inactive", environment: "test" }),
        integration({ name: "Vigente" }),
      ]);
    render(cards());

    const inactive = await cardOf("Vieja");
    expect(fieldOf(inactive, STATUS_CARDS_TEXTS.status)).toHaveTextContent(/^Inactiva$/);
    expect(inactive).toHaveTextContent("Pruebas");
    expect(await cardOf("Vigente")).toBeVisible();
    expect(screen.queryByText("Baja")).toBeNull();
    expect(screen.getAllByRole("heading", { level: 3 })).toHaveLength(2);
  });

  it("test_Q_445_only_disconnected_shows_the_empty_state", async () => {
    network.respond = () => page([integration({ status: "disconnected" })]);
    render(cards());

    expect(await screen.findByRole("region", { name: STATUS_CARDS_TEXTS.empty })).toBeVisible();
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("test_Q_445_a_first_page_of_disconnected_does_not_hide_the_next_one", async () => {
    network.respond = (request) =>
      new URL(request.url).searchParams.get("page") === "1"
        ? page([integration({ status: "disconnected" })], 2, "/api/integrations/?page=2")
        : page([integration({ name: "Segunda" })], 2);
    render(cards());

    expect(await cardOf("Segunda")).toBeVisible();
    expect(screen.queryByRole("region", { name: STATUS_CARDS_TEXTS.empty })).toBeNull();
  });

  it("test_RN_INT_20_unavailable_provider_without_capabilities_is_explained", async () => {
    network.respond = () => page([integration({ provider_available: false, capabilities: [] })]);
    render(cards());

    const card = await cardOf("Mostrador");
    expect(within(card).getByText(STATUS_CARDS_TEXTS.providerUnavailable)).toBeVisible();
    expect(fieldOf(card, STATUS_CARDS_TEXTS.capabilities)).toHaveTextContent(
      STATUS_CARDS_TEXTS.noCapabilities,
    );
  });

  it("test_RF_INT_03_reads_every_page", async () => {
    network.respond = (request) =>
      new URL(request.url).searchParams.get("page") === "1"
        ? page([integration({ name: "Primera" })], 2, "/api/integrations/?page=2")
        : page([integration({ name: "Segunda" })], 2);
    render(cards());

    expect(await cardOf("Primera")).toBeVisible();
    expect(await cardOf("Segunda")).toBeVisible();
    const queries = network.requests.map((request) => new URL(request.url).searchParams);
    expect(queries.map((query) => query.get("page"))).toEqual(["1", "2"]);
    expect(queries[0]!.get("page_size")).toBe(String(INTEGRATIONS_PAGE_SIZE));
  });

  it("test_RF_INT_03_a_next_that_never_ends_stops_at_count", async () => {
    network.respond = () => page([integration()], 1, "/api/integrations/?page=9");
    render(cards());

    await cardOf("Mostrador");
    expect(network.requests).toHaveLength(1);
  });

  it("test_RF_INT_03_loading_shows_skeleton_cards", () => {
    network.respond = () => new Promise<Response>(() => undefined);
    render(cards());

    const status = screen.getByRole("status", { name: STATUS_CARDS_TEXTS.loading });
    expect(status.querySelectorAll('[data-skeleton="card"]')).toHaveLength(STATUS_CARDS_SKELETONS);
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("test_RF_INT_03_empty_says_no_provider_is_connected", async () => {
    network.respond = () => page([]);
    render(cards());

    const empty = await screen.findByRole("region", {
      name: "Todavía no conectaste ningún proveedor",
    });
    expect(within(empty).queryByRole("button")).toBeNull();
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("test_RF_INT_03_error_retries_the_same_request", async () => {
    network.respond = () => problem(500, "internal_error", "Error interno");
    render(cards());

    expect(await screen.findByText("Error interno")).toBeVisible();
    network.respond = () => page([integration()]);
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await cardOf("Mostrador")).toBeVisible();
  });

  it("test_RF_INT_03_forbidden_shows_no_permission", async () => {
    network.respond = () => problem(403, "forbidden", "No tenés permiso");
    render(cards());

    expect(await screen.findByRole("region", { name: STATUS_CARDS_TEXTS.forbidden })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Reintentar" })).toBeNull();
  });

  it("test_RF_INT_03_no_request_without_a_company", async () => {
    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(null));
    render(cards());
    // A query that should not have started would have settled by now.
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 50));
    });

    expect(screen.getByRole("status", { name: STATUS_CARDS_TEXTS.loading })).toBeVisible();
    expect(network.requests).toHaveLength(0);
  });

  it("test_RF_INT_03_changing_company_never_shows_the_previous_cards", async () => {
    network.respond = (request) =>
      request.headers.get(ORGANIZATION_HEADER) === ACME.id
        ? page([integration({ name: "De Acme" })])
        : page([integration({ name: "De Beta" })]);
    const queryClient = newQueryClient();
    const { rerender } = render(cards(queryClient));
    await cardOf("De Acme");

    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(BETA.id));
    rerender(cards(queryClient));
    expect(screen.queryByRole("heading", { level: 3, name: "De Acme" })).toBeNull();
    expect(await cardOf("De Beta")).toBeVisible();
  });
});
