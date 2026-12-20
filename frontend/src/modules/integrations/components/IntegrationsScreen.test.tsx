import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import IntegrationsPage from "@/app/(dashboard)/configuracion/integraciones/page";
import { ORGANIZATION_HEADER } from "@/lib/api-client";
import {
  currentOrganization,
  json,
  problem,
  READ_ACTIONS,
} from "@/modules/tenancy/components/branches.test-helpers";
import {
  ACME,
  activeOrganizationResult,
  BETA,
} from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";
import type { OrganizationAction } from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";

import type { Integration } from "../hooks/useIntegrations";
import { CARD_TEXTS } from "./IntegrationCard";
import { integration, management, pagedAnswer } from "./integrations.test-helpers";
import { INTEGRATIONS_SKELETONS, INTEGRATIONS_TEXTS } from "./IntegrationsScreen";

// The screen talks to a fake BFF through the real api-client: what is checked is what goes on the
// wire (path, company header, filter, pages) and what is shown from the contract's answers. Who may
// open it comes only from the company's `allowed_actions` (Q-434 a), never from the role.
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

const CURRENT = "/api/organizations/current/";
const LIST = "/api/integrations/";
const MANAGER: OrganizationAction[] = [...READ_ACTIONS, "integration_provider.list"];

const pathOf = (request: Request) => new URL(request.url).pathname;
const listRequests = () => network.requests.filter((request) => pathOf(request) === LIST);

function backend(list: readonly Integration[] | Respond, allowed = MANAGER): Respond {
  return (request) => {
    if (pathOf(request) === CURRENT) return json(currentOrganization(allowed));
    if (pathOf(request) !== LIST) return problem(404, "not_found", "No encontrado");
    return typeof list === "function" ? list(request) : pagedAnswer(request, list);
  };
}

function newQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function page(queryClient = newQueryClient()) {
  return (
    <QueryClientProvider client={queryClient}>
      <IntegrationsPage />
    </QueryClientProvider>
  );
}

async function cardOf(name: string): Promise<HTMLElement> {
  return (await screen.findByRole("heading", { level: 2, name })).closest("li")!;
}

function fieldOf(card: HTMLElement, label: string): HTMLElement {
  return within(card).getByText(label, { selector: "dt" }).nextElementSibling as HTMLElement;
}

async function filterBy(name: string) {
  await userEvent.click(await screen.findByRole("button", { name }));
}

const ACTIVE = integration({ name: "Vigente" });
const INACTIVE = integration({ name: "Pausada", status: "inactive", environment: "test" });
const DISCONNECTED = integration({
  name: "Vieja",
  status: "disconnected",
  connection_status: "unverified",
  management: management({ connection_checked_at: null }),
});
const ALL = [ACTIVE, INACTIVE, DISCONNECTED];

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  network.requests.length = 0;
  network.respond = () => new Response(null, { status: 500 });
});

describe("IntegrationsScreen (RF-INT-03, spec §14, design.md §3.9)", () => {
  it("test_RF_INT_03_lists_every_status_from_every_page", async () => {
    network.respond = backend(ALL);
    render(page());

    expect(screen.getByRole("heading", { level: 1, name: "Integraciones" })).toBeVisible();
    const active = await cardOf("Vigente");
    expect(screen.getByRole("listitem", { name: "Vigente" })).toBe(active);
    expect(active).toHaveTextContent("Proveedor de prueba · Producción");
    expect(fieldOf(active, CARD_TEXTS.status)).toHaveTextContent(/^Activa$/);
    expect(fieldOf(active, CARD_TEXTS.connection)).toHaveTextContent(/^Conectada$/);
    expect(fieldOf(active, INTEGRATIONS_TEXTS.checkedAt)).toHaveTextContent("01/12/2026, 12:30");
    const inactive = await cardOf("Pausada");
    expect(inactive).toHaveTextContent("Pruebas");
    expect(fieldOf(inactive, CARD_TEXTS.status)).toHaveTextContent(/^Inactiva$/);
    // Unlike Inicio (Q-445 a), a disconnected one is seen here.
    const disconnected = await cardOf("Vieja");
    expect(fieldOf(disconnected, CARD_TEXTS.status)).toHaveTextContent(/^Desconectada$/);
    expect(fieldOf(disconnected, INTEGRATIONS_TEXTS.checkedAt)).toHaveTextContent(
      INTEGRATIONS_TEXTS.neverChecked,
    );

    expect(listRequests()).toHaveLength(3);
    for (const request of network.requests) {
      expect(request.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
    }
    expect(new URL(listRequests()[0]!.url).searchParams.has("status")).toBe(false);
  });

  it.each([
    ["Activas", "active", "Vigente"],
    ["Inactivas", "inactive", "Pausada"],
    ["Desconectadas", "disconnected", "Vieja"],
  ])("test_RF_INT_03_filter_%s_asks_the_backend", async (label, status, name) => {
    network.respond = backend(ALL);
    render(page());
    await cardOf("Vigente");
    network.requests.length = 0;
    await filterBy(label);

    await waitFor(() => expect(screen.getAllByRole("heading", { level: 2 })).toHaveLength(1));
    expect(await cardOf(name)).toBeVisible();
    const [request] = listRequests();
    expect(new URL(request!.url).searchParams.get("status")).toBe(status);
    expect(screen.getByRole("button", { name: label })).toHaveAttribute("aria-pressed", "true");

    await filterBy("Todas");
    expect(await cardOf("Vigente")).toBeVisible();
    expect(screen.getAllByRole("heading", { level: 2 })).toHaveLength(3);
  });

  it("test_RF_INT_03_filter_is_a_named_group_and_picking_it_again_keeps_it", async () => {
    network.respond = backend(ALL);
    render(page());
    await cardOf("Vigente");
    const filter = screen.getByRole("group", { name: "Filtrar integraciones por estado" });
    const active = within(filter).getByRole("button", { name: "Activas" });
    await userEvent.click(active);
    await waitFor(() => expect(screen.getAllByRole("heading", { level: 2 })).toHaveLength(1));
    const asked = listRequests().length;

    // MUI sends `null` for the button already picked.
    await userEvent.click(active);
    expect(active).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByRole("heading", { level: 2 })).toHaveLength(1);
    expect(listRequests()).toHaveLength(asked);
  });

  it("test_RF_INT_03_empty_says_no_provider_is_connected", async () => {
    network.respond = backend([]);
    render(page());

    const empty = await screen.findByRole("region", {
      name: "Todavía no conectaste ningún proveedor",
    });
    // Without `integration.create` (a suspended company, Q-447 a) there is nothing to press.
    expect(within(empty).queryByRole("button")).toBeNull();
    expect(screen.queryByRole("button", { name: /Conectar/ })).toBeNull();
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("test_Q_447_connect_only_with_the_create_action_of_the_company", async () => {
    network.respond = backend([], [...MANAGER, "integration.create"]);
    render(page());

    const empty = await screen.findByRole("region", { name: INTEGRATIONS_TEXTS.empty.all });
    expect(screen.getByRole("button", { name: "Conectar proveedor" })).toBeVisible();
    await userEvent.click(within(empty).getByRole("button", { name: "Conectar" }));
    expect(await screen.findByRole("dialog", { name: "Conectar proveedor" })).toBeVisible();
  });

  it.each([
    ["Activas", [DISCONNECTED], "No hay integraciones activas"],
    ["Inactivas", [ACTIVE], "No hay integraciones inactivas"],
    ["Desconectadas", [ACTIVE], "No hay integraciones desconectadas"],
  ])("test_RF_INT_03_empty_filter_%s_says_which_are_missing", async (label, list, text) => {
    network.respond = backend(list);
    render(page());
    await filterBy(label);

    expect(await screen.findByRole("region", { name: text })).toBeVisible();
    expect(screen.queryByRole("region", { name: INTEGRATIONS_TEXTS.empty.all })).toBeNull();
  });

  it("test_RF_INT_03_error_retries_the_same_request", async () => {
    network.respond = backend(() =>
      problem(503, "service_unavailable", "Servicio no disponible", { detail: "raw-detail" }),
    );
    render(page());

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Servicio no disponible");
    expect(document.body.innerHTML).not.toContain("raw-detail");
    network.respond = backend([ACTIVE]);
    await userEvent.click(within(alert).getByRole("button", { name: "Reintentar" }));
    expect(await cardOf("Vigente")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("test_RN_INT_20_without_the_section_action_shows_no_permission_and_asks_nothing", async () => {
    // The list itself answers every role (the summary): the section is owner's and admin's.
    network.respond = backend(ALL, READ_ACTIONS);
    render(page());

    expect(await screen.findByRole("region", { name: INTEGRATIONS_TEXTS.forbidden })).toBeVisible();
    expect(screen.queryByRole("group", { name: INTEGRATIONS_TEXTS.filterLabel })).toBeNull();
    expect(screen.queryByText("Vigente")).toBeNull();
    expect(listRequests()).toHaveLength(0);
  });

  it("test_RN_INT_20_a_403_of_the_list_shows_no_permission", async () => {
    network.respond = backend(() => problem(403, "forbidden", "No tenés permiso"));
    render(page());

    expect(await screen.findByRole("region", { name: INTEGRATIONS_TEXTS.forbidden })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Reintentar" })).toBeNull();
    // Nothing to filter either: no group and none of its buttons.
    expect(screen.queryByRole("group")).toBeNull();
    expect(screen.queryByRole("button", { name: "Todas" })).toBeNull();
  });

  it("test_Q_434_unknown_actions_show_an_error_and_never_the_list", async () => {
    network.respond = (request) =>
      pathOf(request) === CURRENT
        ? problem(500, "internal_error", "Error interno")
        : pagedAnswer(request, ALL);
    render(page());

    const alert = await screen.findByRole("alert");
    expect(screen.queryByRole("region", { name: INTEGRATIONS_TEXTS.forbidden })).toBeNull();
    expect(listRequests()).toHaveLength(0);
    network.respond = backend(ALL);
    await userEvent.click(within(alert).getByRole("button", { name: "Reintentar" }));
    expect(await cardOf("Vigente")).toBeVisible();
  });

  it("test_RF_INT_03_suspended_company_still_reads_the_list", async () => {
    // "Organización suspendida (solo lectura)" is the banner of the shell (SuspendedBanner).
    network.respond = (request) =>
      pathOf(request) === CURRENT
        ? json({ ...currentOrganization(MANAGER), status: "suspended" })
        : pagedAnswer(request, [integration({ name: "Vigente", allowed_actions: [] })]);
    render(page());

    expect(await cardOf("Vigente")).toBeVisible();
  });

  it.each([
    ["the actions", CURRENT],
    ["the list", LIST],
  ])("test_RF_INT_03_skeleton_while_%s_load", async (_what, pending) => {
    const answer = backend(ALL);
    network.respond = (request) =>
      pathOf(request) === pending ? new Promise<Response>(() => undefined) : answer(request);
    render(page());
    await waitFor(() => expect(network.requests.map(pathOf)).toContain(pending));

    const status = screen.getByRole("status", { name: INTEGRATIONS_TEXTS.loading });
    expect(status).toHaveAttribute("aria-busy", "true");
    expect(status.querySelectorAll('[data-skeleton="card"]')).toHaveLength(INTEGRATIONS_SKELETONS);
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("test_RF_INT_03_card_shows_only_the_list_data_and_no_dead_action", async () => {
    network.respond = backend([
      integration({
        id: "integration-of-the-card",
        name: "Vigente",
        connection_status: "credentials_invalid",
        provider_available: false,
        management: management({
          connection_reason: "raw-reason",
          account_id: "account-of-the-detail",
          configuration: { setting: "configuration-value" },
          credentials: {
            public_fields: { alias: "public-value" },
            secret_fields: [{ name: "secret-field-name", configured: true }],
            updated_at: "2026-12-01T12:00:00Z",
          },
          webhook_route_key: "route-key-value",
        }),
      }),
    ]);
    render(page());

    const card = await cardOf("Vigente");
    expect(fieldOf(card, CARD_TEXTS.connection)).toHaveTextContent("Credenciales inválidas");
    expect(within(card).getByText(CARD_TEXTS.providerUnavailable)).toBeVisible();
    for (const hidden of [
      "raw-reason",
      "account-of-the-detail",
      "configuration-value",
      "public-value",
      "secret-field-name",
      "route-key-value",
    ]) {
      expect(document.body.innerHTML).not.toContain(hidden);
    }
    expect(within(card).getByRole("link", { name: "Vigente" })).toHaveAttribute(
      "href",
      "/configuracion/integraciones/integration-of-the-card",
    );
    expect(within(card).queryByRole("button")).toBeNull();
  });

  it("test_RF_INT_03_changing_company_shows_only_its_integrations_without_the_filter", async () => {
    const acme = backend([ACTIVE]);
    const beta = backend([integration({ name: "De Beta" })]);
    network.respond = (request) =>
      (request.headers.get(ORGANIZATION_HEADER) === ACME.id ? acme : beta)(request);
    const queryClient = newQueryClient();
    const { rerender } = render(page(queryClient));
    await filterBy("Activas");
    await cardOf("Vigente");

    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(BETA.id));
    rerender(page(queryClient));
    expect(screen.queryByText("Vigente")).toBeNull();
    expect(await cardOf("De Beta")).toBeVisible();
    expect(screen.getByRole("button", { name: "Todas" })).toHaveAttribute("aria-pressed", "true");
  });

  it("test_RF_INT_03_a_late_answer_of_the_previous_company_is_not_shown", async () => {
    const answers = new Map<string, (response: Response) => void>();
    network.respond = (request) =>
      pathOf(request) === CURRENT
        ? json(currentOrganization(MANAGER))
        : new Promise<Response>((resolve) => {
            answers.set(request.headers.get(ORGANIZATION_HEADER)!, resolve);
          });
    const answer = async (organizationId: string, name: string) => {
      const list = { count: 1, next: null, previous: null, results: [integration({ name })] };
      await act(async () => {
        answers.get(organizationId)!(json(list));
        await new Promise((resolve) => setTimeout(resolve, 50));
      });
    };
    const queryClient = newQueryClient();
    const { rerender } = render(page(queryClient));
    await waitFor(() => expect(answers.has(ACME.id)).toBe(true));
    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(BETA.id));
    rerender(page(queryClient));
    await waitFor(() => expect(answers.has(BETA.id)).toBe(true));

    await answer(ACME.id, "De Acme");
    expect(screen.queryByText("De Acme")).toBeNull();
    expect(screen.getByRole("status", { name: INTEGRATIONS_TEXTS.loading })).toBeVisible();
    await answer(BETA.id, "De Beta");
    expect(await cardOf("De Beta")).toBeVisible();
    expect(screen.queryByText("De Acme")).toBeNull();
  });
});
