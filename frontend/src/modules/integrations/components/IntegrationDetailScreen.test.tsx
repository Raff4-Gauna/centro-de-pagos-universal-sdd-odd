import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import IntegrationDetailPage from "@/app/(dashboard)/configuracion/integraciones/[id]/page";
import { ORGANIZATION_HEADER } from "@/lib/api-client";
import { json, problem, READ_ACTIONS } from "@/modules/tenancy/components/branches.test-helpers";
import {
  ACME,
  activeOrganizationResult,
  BETA,
} from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { connectionReasonText } from "../lib/connection-messages";
import { CATALOG, pathOf, READERS } from "./create-integration.test-helpers";
import { DETAIL, detail, detailBackend, ID } from "./integration-detail.test-helpers";
import { CREDENTIALS_TEXTS } from "./CredentialsDialog";
import { EDIT_TEXTS } from "./EditIntegrationDialog";
import { DETAIL_TEXTS } from "./IntegrationDetailScreen";
import { SECTION_TEXTS } from "./IntegrationDetailSections";
import { management } from "./integrations.test-helpers";
import { WEBHOOK_KEY_TEXTS } from "./WebhookKeyPanel";

// The detail from its real page and the real api-client against a fake BFF: what is asked, and
// what each answer of the contract shows. The test on demand: ConnectionTestButton.test.tsx; the
// webhook key: WebhookKeyPanel.test.tsx.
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

const asked = (path: string) => network.requests.filter((request) => pathOf(request) === path);

async function page(id = ID, client?: QueryClient) {
  const queryClient = client ?? new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const content = await IntegrationDetailPage({ params: Promise.resolve({ id }) });
  return <QueryClientProvider client={queryClient}>{content}</QueryClientProvider>;
}

async function open(respond: Respond, id = ID) {
  network.respond = respond;
  return render(await page(id));
}

const title = () => screen.findByRole("heading", { level: 1, name: "Mostrador" });
const fieldOf = (label: string) =>
  screen.getByText(label, { selector: "dt" }).nextElementSibling as HTMLElement;
const back = () => screen.getByRole("link", { name: DETAIL_TEXTS.back });

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  network.requests.length = 0;
});

describe("IntegrationDetailScreen (RF-INT-03, spec §14, design.md §3.9)", () => {
  it("test_RF_INT_03_shows_the_data_the_backend_gives_to_owner_and_admin", async () => {
    await open(detailBackend({}));

    expect(await title()).toBeVisible();
    expect(screen.getByText("Proveedor Alfa · Producción")).toBeVisible();
    expect(fieldOf(SECTION_TEXTS.status)).toHaveTextContent(/^Activa$/);
    expect(fieldOf(SECTION_TEXTS.connection)).toHaveTextContent(/^Conectada$/);
    expect(fieldOf(SECTION_TEXTS.checkedAt)).toHaveTextContent("01/12/2026, 12:30");
    expect(fieldOf(SECTION_TEXTS.account)).toHaveTextContent("account-987");
    expect(await screen.findByText("Número de cliente")).toBeVisible();
    expect(fieldOf("Número de cliente")).toHaveTextContent("cliente-1");
    expect(fieldOf("Leyenda")).toHaveTextContent("Tienda");
    expect(fieldOf("Avisar")).toHaveTextContent("No");
    expect(fieldOf(SECTION_TEXTS.capabilities)).toHaveTextContent("Cobro con QR");
    expect(back()).toHaveAttribute("href", "/configuracion/integraciones");
    expect(asked(DETAIL)).toHaveLength(1);
    expect(asked(DETAIL)[0]!.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
  });

  it("test_RN_INT_04_a_secret_is_only_configured_with_its_date", async () => {
    await open(detailBackend({}));
    await title();

    await screen.findByText("Token de acceso");
    expect(fieldOf("Token de acceso")).toHaveTextContent(
      "Configurado · actualizado el 02/12/2026, 09:00",
    );
    // The only field is the webhook key's, read-only.
    const key = screen.getByRole("textbox", { name: WEBHOOK_KEY_TEXTS.field });
    expect(Array.from(document.querySelectorAll("input"))).toEqual([key]);
    expect(key).toHaveAttribute("readonly");
  });

  it("test_RN_INT_04_a_value_the_schema_calls_secret_is_never_shown", async () => {
    // It would be a defect of the backend: the screen does not make it worse.
    const leaking = detail({
      management: management({
        configuration: { api_token: "leaked-in-configuration" },
        credentials: {
          public_fields: { api_token: "leaked-value", other_secret: "leaked-other" },
          secret_fields: [{ name: "other_secret", configured: true }],
          updated_at: "2026-12-02T12:00:00Z",
        },
      }),
    });
    await open(detailBackend({ shown: leaking }));
    await title();
    await waitFor(() => expect(screen.getAllByText("Token de acceso")).not.toHaveLength(0));
    expect(document.body.innerHTML).not.toContain("leaked-");
  });

  it("test_RN_INT_04_until_the_schema_is_known_no_field_is_shown", async () => {
    await open(detailBackend({ catalog: () => new Promise<Response>(() => undefined) }));
    await title();
    expect(screen.getByRole("status", { name: SECTION_TEXTS.loadingFields })).toBeVisible();
    expect(screen.queryByText("cliente-1")).toBeNull();
    expect(screen.queryByText("Tienda")).toBeNull();
  });

  it.each([
    ["without_the_provider", () => json([])],
    ["that_fails", () => problem(500, "internal_error", "x")],
  ])("test_Q_422_a_catalog_%s_shows_the_fields_by_their_name", async (_case, catalog) => {
    await open(detailBackend({ catalog, shown: detail({ provider_available: false }) }));
    await title();
    expect(await screen.findByText("client_id")).toBeVisible();
    expect(fieldOf("client_id")).toHaveTextContent("cliente-1");
    expect(fieldOf("api_token")).toHaveTextContent(/^Configurado/);
    expect(screen.getByText(SECTION_TEXTS.providerUnavailable)).toBeVisible();
  });

  it("test_RN_INT_21_a_failed_connection_says_why_and_not_the_reason", async () => {
    const shown = detail({
      connection_status: "connection_error",
      management: management({
        connection_reason: "provider_rate_limited",
        account_id: null,
        account_unconfirmed: true,
      }),
    });
    await open(detailBackend({ shown }));
    await title();

    expect(screen.getByText(connectionReasonText("provider_rate_limited"))).toBeVisible();
    expect(document.body.innerHTML).not.toContain("provider_rate_limited");
    expect(fieldOf(SECTION_TEXTS.account)).toHaveTextContent(SECTION_TEXTS.noAccount);
    expect(screen.getByText(SECTION_TEXTS.unconfirmed)).toBeVisible();
  });

  it("test_RN_INT_24_a_disconnected_one_has_no_credentials_nor_test", async () => {
    const shown = detail({
      status: "disconnected",
      connection_status: "unverified",
      allowed_actions: ["integration.update", "integration.reactivate"],
      management: management({
        connection_checked_at: null,
        disconnected_at: "2026-12-04T12:00:00Z",
      }),
    });
    await open(detailBackend({ shown }));
    await title();

    expect(await screen.findByText(SECTION_TEXTS.noCredentials)).toBeVisible();
    expect(fieldOf(SECTION_TEXTS.disconnectedAt)).toHaveTextContent("04/12/2026, 09:00");
    expect(fieldOf(SECTION_TEXTS.checkedAt)).toHaveTextContent(SECTION_TEXTS.neverChecked);
    // No test, no lifecycle button: it comes back only with new credentials (CredentialsDialog).
    // Copying the webhook key is not an action; without `integration.regenerate_webhook_key` it
    // is not regenerated.
    expect(screen.getAllByRole("button").map(({ textContent }) => textContent)).toEqual([
      EDIT_TEXTS.edit,
      CREDENTIALS_TEXTS.reactivate,
      WEBHOOK_KEY_TEXTS.copy,
    ]);
  });

  it("test_RN_INT_20_without_the_section_action_nothing_is_asked", async () => {
    await open(detailBackend({ allowed: READ_ACTIONS }));
    expect(await screen.findByRole("region", { name: DETAIL_TEXTS.forbidden })).toBeVisible();
    expect(asked(DETAIL)).toHaveLength(0);
    expect(asked(CATALOG)).toHaveLength(0);
  });

  it("test_RN_INT_20_the_summary_of_other_roles_is_not_a_detail", async () => {
    const summary = detail();
    delete summary.management;
    await open(detailBackend({ shown: summary }));
    expect(await screen.findByRole("region", { name: DETAIL_TEXTS.forbidden })).toBeVisible();
    expect(screen.queryByText("Mostrador")).toBeNull();
  });

  it("test_RN_INT_08_a_403_shows_no_permission", async () => {
    await open(detailBackend({ shown: () => problem(403, "forbidden", "x") }));
    expect(await screen.findByRole("region", { name: DETAIL_TEXTS.forbidden })).toBeVisible();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("test_RN_INT_09_a_404_says_it_does_not_exist_and_offers_the_list", async () => {
    const gone = () => problem(404, "not_found", "x", { detail: "raw-detail" });
    await open(detailBackend({ shown: gone }));
    expect(await screen.findByRole("region", { name: DETAIL_TEXTS.missing })).toBeVisible();
    expect(back()).toBeVisible();
    expect(document.body.innerHTML).not.toContain("raw-detail");
  });

  it.each(["..", "not-an-id", `${ID}/test-connection`])(
    "test_RN_INT_09_an_address_without_an_id_%s_is_not_asked",
    async (id) => {
      await open(detailBackend({}), encodeURIComponent(id));
      expect(await screen.findByRole("region", { name: DETAIL_TEXTS.missing })).toBeVisible();
      expect(network.requests.filter(({ url }) => url.includes("/api/integrations"))).toEqual([]);
    },
  );

  it("test_RF_INT_03_an_error_retries_the_same_request", async () => {
    const failing = () => problem(503, "service_unavailable", "Servicio no disponible");
    await open(detailBackend({ shown: failing }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Servicio no disponible");
    network.respond = detailBackend({});
    await userEvent.click(within(alert).getByRole("button", { name: "Reintentar" }));
    expect(await title()).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("test_RF_INT_03_skeleton_while_it_loads", async () => {
    await open(detailBackend({ shown: () => new Promise<Response>(() => undefined) }));
    expect(await screen.findByRole("status", { name: "Cargando" })).toHaveAttribute(
      "aria-busy",
      "true",
    );
  });

  it("test_RN_INT_15_suspended_is_read_only", async () => {
    await open(detailBackend({ allowed: READERS, shown: detail({ allowed_actions: [] }) }));
    expect(await title()).toBeVisible();
    // Copying the webhook key reads, so it stays.
    expect(screen.getAllByRole("button").map(({ textContent }) => textContent)).toEqual([
      WEBHOOK_KEY_TEXTS.copy,
    ]);
  });

  it("test_RN_INT_09_changing_company_does_not_show_the_previous_one", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const acme = detailBackend({});
    const beta = detailBackend({ shown: () => problem(404, "not_found", "x") });
    network.respond = (request) =>
      (request.headers.get(ORGANIZATION_HEADER) === ACME.id ? acme : beta)(request);
    const { rerender } = render(await page(ID, client));
    await title();
    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(BETA.id));
    rerender(await page(ID, client));

    expect(screen.queryByText("Mostrador")).toBeNull();
    expect(await screen.findByRole("region", { name: DETAIL_TEXTS.missing })).toBeVisible();
  });
});
