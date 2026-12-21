import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import IntegrationsPage from "@/app/(dashboard)/configuracion/integraciones/page";
import { ORGANIZATION_HEADER } from "@/lib/api-client";
import { json, problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { refusedConnectionText, untestedConnectionText } from "../lib/connection-messages";
import { CONNECTION_FORM_ERRORS } from "../lib/create-integration-form";
import { REFUSAL_TEXTS } from "../lib/create-integration-refusal";
import { SCHEMA_FIELD_ERRORS } from "../lib/schema-to-zod";
import {
  ALFA,
  button,
  CATALOG,
  click,
  connect,
  connectBackend,
  createdAnswer,
  fillFields,
  LIST,
  LONG_TEST,
  nameInput,
  pathOf,
  pick,
  reachFields,
  READERS,
  SECRET,
  secretInput,
} from "./create-integration.test-helpers";
import { CREATE_INTEGRATION_TEXTS as TEXTS } from "./CreateIntegrationDialog";
import { STEP_TEXTS } from "./CreateIntegrationSteps";
import { integration } from "./integrations.test-helpers";
import { INTEGRATIONS_TEXTS } from "./IntegrationsScreen";

// The dialog from the real screen and the real api-client against a fake BFF: what goes on the
// wire and what is shown for each answer of design.md §6.2. Secrets: CreateIntegrationSecrets.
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

const posts = () => network.requests.filter(({ method }) => method === "POST");
const reads = (path: string) =>
  network.requests.filter((request) => request.method === "GET" && pathOf(request) === path);

async function openDialog(respond: Respond) {
  network.respond = respond;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <IntegrationsPage />
    </QueryClientProvider>,
  );
  await userEvent.click(await screen.findByRole("button", { name: INTEGRATIONS_TEXTS.connect }));
  return screen.findByRole("dialog", { name: TEXTS.title });
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  network.requests.length = 0;
});

describe("CreateIntegrationDialog (RF-INT-02, spec §14, design.md §3.9)", () => {
  it(
    "test_RF_INT_02_goes_from_the_catalog_to_the_request_and_reads_the_list_again",
    async () => {
      const dialog = await openDialog(connectBackend({}));
      await connect();

      expect(posts()).toHaveLength(1);
      expect(pathOf(posts()[0]!)).toBe(LIST);
      expect(posts()[0]!.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
      expect(await posts()[0]!.json()).toEqual({
        provider_code: "alfa",
        name: "Mostrador",
        environment: "test",
        credentials: { api_token: SECRET, client_id: "cliente-1" },
        configuration: {},
      });
      expect(reads(CATALOG)[0]!.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
      expect(within(dialog).getByRole("heading", { name: TEXTS.connected })).toHaveFocus();
      expect(within(dialog).getByRole("alert")).toHaveTextContent(TEXTS.connectedText("Mostrador"));
      await waitFor(() => expect(reads(LIST)).toHaveLength(2));

      await click(TEXTS.close);
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(screen.getByRole("button", { name: INTEGRATIONS_TEXTS.connect })).toHaveFocus();
    },
    LONG_TEST,
  );

  it("test_RF_INT_02_the_first_one_leaves_the_focus_on_a_button_that_still_exists", async () => {
    network.respond = connectBackend({});
    render(
      <QueryClientProvider client={new QueryClient()}>
        <IntegrationsPage />
      </QueryClientProvider>,
    );
    const first = await screen.findByRole("button", { name: INTEGRATIONS_TEXTS.connectFirst });
    expect(document.body).toHaveFocus();
    await userEvent.click(first);
    const create = () => {
      network.respond = connectBackend({ list: [integration({ name: "Mostrador" })] });
      return createdAnswer({ result: "connected", reason: null });
    };
    network.respond = connectBackend({ create });
    await connect();
    await waitFor(() => expect(first).not.toBeInTheDocument());
    await click(TEXTS.close);

    expect(screen.getByRole("button", { name: INTEGRATIONS_TEXTS.connect })).toHaveFocus();
  });

  it("test_RF_INT_01_steps_show_only_what_the_provider_declares", async () => {
    const dialog = await openDialog(connectBackend({}));
    expect(await screen.findByRole("heading", { name: STEP_TEXTS.provider })).toHaveFocus();
    await pick("Proveedor Beta");
    expect(screen.getByRole("heading", { name: STEP_TEXTS.details })).toHaveFocus();
    // One environment only: there is nothing to choose.
    expect(screen.getByRole("combobox", { name: /Ambiente/ })).toHaveTextContent("Producción");
    await userEvent.type(await nameInput(), "Beta{Enter}");

    expect(await screen.findByLabelText(/Clave de firma/)).toHaveAttribute("type", "password");
    expect(within(dialog).queryByLabelText(/Token de acceso/)).toBeNull();
    expect(within(dialog).queryByRole("group", { name: STEP_TEXTS.configuration })).toBeNull();
  });

  it("test_RN_INT_07_the_mistakes_are_shown_in_their_step_before_sending", async () => {
    await openDialog(connectBackend({}));
    await pick("Proveedor Alfa");
    await click(TEXTS.next);
    expect(await screen.findByText(CONNECTION_FORM_ERRORS.nameRequired)).toBeVisible();
    expect(screen.getByText(CONNECTION_FORM_ERRORS.environment)).toBeVisible();
    expect(await nameInput()).toHaveFocus();
    await click(TEXTS.back);
    await reachFields();
    await click(TEXTS.connect);

    expect(await screen.findByText(SCHEMA_FIELD_ERRORS.required("Token de acceso"))).toBeVisible();
    await waitFor(async () => expect(await secretInput()).toHaveFocus());
    expect(posts()).toHaveLength(0);
  });

  it.each([
    "timeout",
    "connection_failed",
    "provider_unavailable",
    "provider_rate_limited",
    "provider_unknown",
    "raw-unknown-reason",
  ])("test_RN_INT_22_saved_without_a_test_says_so_%s", async (reason) => {
    const create = () => createdAnswer({ result: "connection_error", reason });
    const dialog = await openDialog(connectBackend({ create }));
    await connect();

    expect(within(dialog).getByRole("heading", { name: TEXTS.untested })).toHaveFocus();
    const alert = within(dialog).getByRole("alert");
    expect(alert).toHaveTextContent(untestedConnectionText(reason));
    expect(alert).toHaveTextContent(TEXTS.untestedText("Mostrador"));
    expect(alert).toHaveClass("MuiAlert-colorWarning");
    // It is saved: the only thing to try again is the test, from the detail.
    expect(alert).not.toHaveTextContent(/de nuevo en|volvé a intentarlo/);
    expect(dialog).not.toHaveTextContent(reason);
    expect(within(dialog).queryByText(TEXTS.connected)).toBeNull();
    expect(within(dialog).getByRole("link", { name: TEXTS.openDetail })).toHaveAttribute(
      "href",
      "/configuracion/integraciones/created-id",
    );
  });

  it.each([
    "auth_invalid",
    "provider_validation",
    "provider_rejected",
    "provider_not_found",
    "raw-unknown-reason",
  ])("test_RN_INT_22_refused_by_the_provider_saves_nothing_and_retries_%s", async (reason) => {
    const refused = () =>
      problem(400, "connection_test_failed", "raw-title", { reason, detail: "raw-detail" });
    const dialog = await openDialog(connectBackend({ create: refused }));
    await connect();

    const alert = within(dialog).getByRole("alert");
    expect(alert).toHaveTextContent(refusedConnectionText(reason));
    expect(alert).toHaveTextContent("No se guardó nada.");
    await waitFor(() => expect(alert).toHaveFocus());
    expect(dialog).not.toHaveTextContent(/raw-/);

    network.respond = connectBackend({});
    await click(TEXTS.connect);
    expect(await within(dialog).findByText(TEXTS.connected)).toBeVisible();
    expect((await posts()[1]!.json()).credentials.api_token).toBe(SECRET);
  });

  it("test_RN_INT_19_an_account_already_connected_never_says_where", async () => {
    const create = () =>
      problem(409, "account_already_connected", "raw-title", { detail: "raw-organization" });
    const dialog = await openDialog(connectBackend({ create }));
    await connect();

    expect(within(dialog).getByRole("alert").textContent).toBe(
      REFUSAL_TEXTS.account_already_connected,
    );
    expect(within(dialog).getByRole("alert")).toHaveClass("MuiAlert-colorError");
    expect(dialog).not.toHaveTextContent(/raw-/);
    expect(button(TEXTS.connect)).toBeEnabled();
  });

  it("test_RN_INT_01_a_taken_name_goes_back_to_its_field", async () => {
    const create = () => problem(409, "conflict", "Conflicto", { detail: "raw-detail" });
    const dialog = await openDialog(connectBackend({ create }));
    await connect();

    expect(await within(dialog).findByText(CONNECTION_FORM_ERRORS.nameTaken)).toBeVisible();
    const name = await nameInput();
    await waitFor(() => expect(name).toHaveFocus());
    expect(name).toBeInvalid();
    expect(name).toHaveAccessibleDescription(CONNECTION_FORM_ERRORS.nameTaken);

    network.respond = connectBackend({});
    await userEvent.type(name, " 2");
    await click(TEXTS.next);
    expect((await secretInput()).value).toBe(SECRET);
    await click(TEXTS.connect);
    expect(await within(dialog).findByText(TEXTS.connected)).toBeVisible();
    expect((await posts()[1]!.json()).name).toBe("Mostrador 2");
  });

  it.each([
    ["the same name", (name: string) => name, REFUSAL_TEXTS.probablySaved],
    ["the same name in capitals", (n: string) => n.toUpperCase(), REFUSAL_TEXTS.probablySaved],
    ["another name", (name: string) => `${name} 2`, CONNECTION_FORM_ERRORS.nameTaken],
  ])(
    "test_RN_INT_01_a_taken_name_after_an_unknown_outcome_with_%s",
    async (_case, rename, message) => {
      const answers = [
        () => Promise.reject(new TypeError("raw-network")),
        () => problem(409, "conflict", "Conflicto"),
      ];
      const create = () => answers.shift()!();
      const dialog = await openDialog(connectBackend({ create }));
      await connect();
      expect(within(dialog).getByRole("alert").textContent).toBe(REFUSAL_TEXTS.uncertain);
      expect(within(dialog).getByRole("alert")).toHaveClass("MuiAlert-colorWarning");

      await click(TEXTS.back);
      const input = await nameInput();
      const renamed = rename(input.value);
      await userEvent.clear(input);
      await userEvent.type(input, renamed);
      await click(TEXTS.next);
      await click(TEXTS.connect);
      expect(await within(dialog).findByText(message)).toBeVisible();
      if (message === REFUSAL_TEXTS.probablySaved) {
        expect(within(dialog).queryByText(CONNECTION_FORM_ERRORS.nameTaken)).toBeNull();
        expect(button(TEXTS.cancel)).toBeEnabled();
      }
      expect(posts()).toHaveLength(2);
    },
  );

  it("test_Q_443_backend_errors_sit_in_their_field_and_section_errors_in_the_dialog", async () => {
    const create = () =>
      problem(400, "validation_error", "raw-title", {
        errors: [
          { field: "credentials.api_token", code: "invalid", message: "raw-message" },
          { field: "credentials", code: "unknown_field", message: "raw-message" },
        ],
      });
    const dialog = await openDialog(connectBackend({ create }));
    await connect();

    const input = await secretInput();
    expect(input).toHaveAccessibleDescription(SCHEMA_FIELD_ERRORS.invalid("Token de acceso"));
    await waitFor(() => expect(input).toHaveFocus());
    expect(within(dialog).getByRole("alert")).toHaveTextContent(REFUSAL_TEXTS.schemaChanged);
    expect(dialog).not.toHaveTextContent(/raw-/);
  });

  it("test_RN_INT_02_a_provider_no_longer_available_goes_back_to_the_catalog", async () => {
    const errors = [{ field: "provider_code", code: "not_available", message: "raw-message" }];
    const create = () => problem(400, "validation_error", "Datos inválidos", { errors });
    const dialog = await openDialog(connectBackend({ create }));
    await connect();

    expect(within(dialog).getByRole("heading", { name: STEP_TEXTS.provider })).toBeVisible();
    expect(within(dialog).getByRole("alert")).toHaveTextContent(REFUSAL_TEXTS.providerGone);
    await waitFor(() => expect(reads(CATALOG)).toHaveLength(2));
  });

  it("test_RN_INT_15_a_company_suspended_meanwhile_ends_the_dialog", async () => {
    const create = () => {
      network.respond = connectBackend({ allowed: READERS });
      return problem(409, "organization_suspended", "Organización suspendida");
    };
    const dialog = await openDialog(connectBackend({ create }));
    await connect();

    expect(within(dialog).getByRole("alert")).toHaveTextContent(
      REFUSAL_TEXTS.organization_suspended,
    );
    expect(within(dialog).queryByLabelText(/Token de acceso/)).toBeNull();
    expect(within(dialog).getAllByRole("button")).toHaveLength(1);
    await click(TEXTS.close);
    expect(screen.queryByRole("button", { name: INTEGRATIONS_TEXTS.connect })).toBeNull();
  });

  it.each([
    ["no network", () => Promise.reject(new TypeError("raw-network"))],
    ["bff timeout", () => problem(504, "bff.upstream_timeout", "raw-title")],
    ["not the contract", () => new Response("raw-html", { status: 201 })],
    ["no test result", () => json(integration(), 201)],
  ])("test_RF_INT_02_an_unknown_outcome_is_not_told_as_failed_%s", async (_case, create) => {
    const dialog = await openDialog(connectBackend({ create }));
    await connect();

    expect(within(dialog).getByRole("alert").textContent).toBe(REFUSAL_TEXTS.uncertain);
    expect(within(dialog).getByRole("alert")).toHaveClass("MuiAlert-colorWarning");
    expect(within(dialog).queryByText(TEXTS.connected)).toBeNull();
    await waitFor(() => expect(reads(LIST)).toHaveLength(2));
  });

  it("test_RF_INT_02_sends_once_and_stays_open_while_the_connection_is_tested", async () => {
    let answer: (response: Response) => void = () => undefined;
    const create = () => new Promise<Response>((resolve) => (answer = resolve));
    await openDialog(connectBackend({ create }));
    await reachFields();
    await fillFields();
    const submit = button(TEXTS.connect);
    fireEvent.click(submit);
    fireEvent.click(submit);

    expect(await screen.findByText(TEXTS.testing)).toBeVisible();
    for (const name of [TEXTS.cancel, TEXTS.back]) expect(button(name)).toBeDisabled();
    expect(await secretInput()).toBeDisabled();
    // Escape from inside the dialog and a click on its backdrop do not close it.
    screen.getByRole("heading", { name: STEP_TEXTS.fields("Proveedor Alfa") }).focus();
    await userEvent.keyboard("{Escape}");
    await userEvent.click(document.querySelector<HTMLElement>(".MuiDialog-container")!);
    expect(screen.getByRole("dialog")).toBeVisible();
    answer(createdAnswer({ result: "connected", reason: null }));
    expect(await screen.findByText(TEXTS.connected)).toBeVisible();
    expect(posts()).toHaveLength(1);
  });

  it("test_RF_INT_01_catalog_loading_error_empty_and_forbidden", async () => {
    let answer: (response: Response) => void = () => undefined;
    const catalog = () => new Promise<Response>((resolve) => (answer = resolve));
    const dialog = await openDialog(connectBackend({ catalog }));
    expect(within(dialog).getByRole("status", { name: STEP_TEXTS.loading })).toBeVisible();
    answer(problem(503, "service_unavailable", "Servicio no disponible"));
    const retry = () => userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Servicio no disponible");

    network.respond = connectBackend({ catalog: () => json([]) });
    await retry();
    expect(await screen.findByRole("region", { name: STEP_TEXTS.noProviders })).toBeVisible();
  });

  it("test_RN_INT_08_a_403_of_the_catalog_shows_no_permission", async () => {
    const catalog = () => problem(403, "forbidden", "Acción no permitida");
    await openDialog(connectBackend({ catalog }));
    expect(await screen.findByRole("region", { name: STEP_TEXTS.forbidden })).toBeVisible();
    expect(screen.queryByRole("button", { name: ALFA.display_name })).toBeNull();
  });
});
