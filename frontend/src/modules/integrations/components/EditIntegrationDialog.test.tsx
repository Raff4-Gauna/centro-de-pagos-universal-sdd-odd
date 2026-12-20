import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

import type { Integration } from "../hooks/useIntegrations";
import { providerCatalogQueryKey } from "../hooks/useProviderCatalog";
import { CONNECTION_FORM_ERRORS } from "../lib/create-integration-form";
import { EDIT_ERROR_TEXTS as ERRORS } from "../lib/edit-integration-errors";
import { ACTION_ERROR_TEXTS } from "../lib/integration-action-errors";
import { SCHEMA_FIELD_ERRORS } from "../lib/schema-to-zod";
import { fieldSpec } from "../lib/schema.test-helpers";
import { pathOf } from "./create-integration.test-helpers";
import { EDIT_TEXTS as TEXTS } from "./EditIntegrationDialog";
import { DETAIL, detail, detailBackend, ID, PROVIDER } from "./integration-detail.test-helpers";
import { IntegrationDetailScreen } from "./IntegrationDetailScreen";
import { management } from "./integrations.test-helpers";

// "Editar" (RF-INT-04, RN-INT-08, Q-450 a), design.md §6.1) inside the real detail, through the real
// api-client against a fake BFF.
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

const LONG_TEST = 20_000;
const PATCH = `PATCH ${DETAIL}`;
const EDITABLE = detail({ allowed_actions: ["integration.update"] });
const CHANGED = { legend: "Sucursal", notify: false };
const invalid = (field: string, code: string) =>
  problem(400, "validation_error", "raw-detail", { errors: [{ field, code, message: "raw" }] });

function withConfiguration(configuration: Record<string, unknown>, name = "Mostrador") {
  const base = EDITABLE.management!;
  return { ...EDITABLE, name, management: management({ ...base, configuration }) } as Integration;
}

// What the server has saved, which another person may change while the dialog is open.
function server(
  start: Integration = EDITABLE,
  patch?: Respond,
  more: Omit<Parameters<typeof detailBackend>[0], "shown" | "routes"> = {},
) {
  const state = { saved: start };
  const answer: Respond = async (request) => {
    const body = (await request.json()) as { name?: string; configuration?: object };
    const { management: kept } = state.saved;
    state.saved = {
      ...state.saved,
      name: body.name ?? state.saved.name,
      management: { ...kept!, configuration: { ...(body.configuration ?? kept!.configuration) } },
    };
    return json(state.saved);
  };
  network.respond = detailBackend({
    ...more,
    shown: () => json(state.saved),
    routes: { [PATCH]: patch ?? answer },
  });
  return state;
}

const patches = () =>
  network.requests.filter((request) => `${request.method} ${pathOf(request)}` === PATCH);
const bodies = () => Promise.all(patches().map((request) => request.clone().json()));

async function page() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const tree = () => (
    <QueryClientProvider client={client}>
      <IntegrationDetailScreen integrationId={ID} />
    </QueryClientProvider>
  );
  const { rerender } = render(tree());
  await screen.findByRole("heading", { level: 1, name: "Mostrador" });
  return { client, again: () => rerender(tree()) };
}

async function openDialog() {
  const shown = await page();
  await userEvent.click(screen.getByRole("button", { name: TEXTS.edit }));
  const dialog = await screen.findByRole("dialog", { name: TEXTS.title });
  await within(dialog).findByLabelText(/Nombre/);
  return { ...shown, dialog };
}

const field = (dialog: HTMLElement, label: RegExp) =>
  within(dialog).getByLabelText<HTMLInputElement>(label);
const nameIn = (dialog: HTMLElement) => field(dialog, /Nombre/);
const legendIn = (dialog: HTMLElement) => field(dialog, /Leyenda/);

function write(input: HTMLElement, value: string) {
  fireEvent.change(input, { target: { value } });
}
const save = (dialog: HTMLElement) =>
  userEvent.click(within(dialog).getByRole("button", { name: TEXTS.save }));

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});
afterEach(() => {
  network.requests.length = 0;
});

describe("EditIntegrationDialog (RF-INT-04, RN-INT-08, Q-450 a)", { timeout: LONG_TEST }, () => {
  it("test_RN_INT_08_without_the_action_there_is_no_button", async () => {
    server(detail({ allowed_actions: ["integration.replace_credentials"] }));
    await page();
    expect(screen.queryByRole("button", { name: TEXTS.edit })).toBeNull();
  });

  it("test_RF_INT_04_starts_with_what_is_saved_and_asks_for_no_credential", async () => {
    server();
    const { dialog } = await openDialog();
    expect(nameIn(dialog)).toHaveValue("Mostrador");
    expect(legendIn(dialog)).toHaveValue("Tienda");
    expect(within(dialog).getByRole("combobox", { name: /Avisar/ })).toHaveTextContent("No");
    for (const { label } of PROVIDER.fields.credentials) {
      expect(within(dialog).queryByLabelText(new RegExp(label))).toBeNull();
    }
    expect(dialog.querySelector("input[type=password]")).toBeNull();
  });

  it("test_RF_INT_04_a_changed_configuration_is_sent_complete", async () => {
    server();
    const { dialog } = await openDialog();
    write(legendIn(dialog), "Sucursal");
    await save(dialog);

    const done = await screen.findByText(TEXTS.saved);
    expect(screen.queryByRole("dialog")).toBeNull();
    await waitFor(() => expect(done.closest("[role=alert]")).toHaveFocus());
    expect(await bodies()).toEqual([{ configuration: CHANGED }]);
    expect(patches()[0]!.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
    expect(await screen.findByText("Sucursal")).toBeVisible();
  });

  it("test_RF_INT_04_an_emptied_optional_field_is_left_out", async () => {
    server();
    const { dialog } = await openDialog();
    write(legendIn(dialog), "");
    await save(dialog);
    await screen.findByText(TEXTS.saved);
    expect(await bodies()).toEqual([{ configuration: { notify: false } }]);
  });

  it("test_RF_INT_04_renaming_sends_only_the_name_even_over_a_stale_value", async () => {
    // A saved value the schema no longer takes does not stop a change of name.
    const { fields } = PROVIDER;
    const configuration = [fieldSpec({ name: "legend", label: "Leyenda", pattern: "[0-9]+" })];
    const catalog = () => json([{ ...PROVIDER, fields: { ...fields, configuration } }]);
    server(EDITABLE, undefined, { catalog });
    const { dialog } = await openDialog();
    write(nameIn(dialog), "  Caja central ");
    await save(dialog);
    expect(await screen.findByRole("heading", { level: 1, name: "Caja central" })).toBeVisible();
    expect(await bodies()).toEqual([{ name: "Caja central" }]);
  });

  it("test_RF_INT_04_without_changes_nothing_is_sent", async () => {
    server();
    const { dialog } = await openDialog();
    await save(dialog);
    expect(await within(dialog).findByText(TEXTS.unchanged)).toBeVisible();
    expect(patches()).toHaveLength(0);
  });

  it("test_RF_INT_04_an_invalid_value_is_not_sent", async () => {
    server();
    const { dialog } = await openDialog();
    write(nameIn(dialog), " ");
    write(legendIn(dialog), "x".repeat(2049));
    await save(dialog);
    expect(await within(dialog).findByText(CONNECTION_FORM_ERRORS.nameRequired)).toBeVisible();
    expect(within(dialog).getByText(SCHEMA_FIELD_ERRORS.tooLong("Leyenda", 2048))).toBeVisible();
    expect(patches()).toHaveLength(0);
  });

  it("test_RF_INT_04_a_taken_name_is_said_under_the_name", async () => {
    server(EDITABLE, () => problem(409, "conflict", "raw-detail"));
    const { dialog } = await openDialog();
    write(nameIn(dialog), "Otra");
    await save(dialog);
    expect(await within(dialog).findByText(CONNECTION_FORM_ERRORS.nameTaken)).toBeVisible();
    await waitFor(() => expect(nameIn(dialog)).toHaveFocus());
    expect(nameIn(dialog)).toHaveValue("Otra");
    expect(document.body).not.toHaveTextContent("raw-detail");
  });

  it("test_RF_INT_04_a_refused_configuration_field_is_said_under_it", async () => {
    server(EDITABLE, () => invalid("configuration.legend", "invalid"));
    const { dialog } = await openDialog();
    write(legendIn(dialog), "Sucursal");
    await save(dialog);
    await within(dialog).findByText(SCHEMA_FIELD_ERRORS.invalid("Leyenda"));
    expect(within(dialog).getByRole("alert")).toHaveTextContent(ERRORS.notSaved);
    await waitFor(() => expect(legendIn(dialog)).toHaveFocus());
  });

  it("test_RF_INT_04_a_final_refusal_only_lets_it_close", async () => {
    server(EDITABLE, () => problem(403, "forbidden", "raw-detail"));
    const { dialog } = await openDialog();
    write(nameIn(dialog), "Otra");
    await save(dialog);
    expect(await within(dialog).findByText(ACTION_ERROR_TEXTS.forbidden)).toBeVisible();
    await waitFor(() => expect(within(dialog).getByRole("alert")).toHaveFocus());
    const buttons = within(dialog).getAllByRole("button");
    expect(buttons.map(({ textContent }) => textContent)).toEqual([TEXTS.close]);
  });

  it("test_RF_INT_04_an_uncertain_answer_is_a_warning_and_saving_again_works", async () => {
    let tries = 0;
    const state = server(EDITABLE, () => {
      tries += 1;
      state.saved = { ...EDITABLE, name: "Otra" }; // the first one went through
      return tries === 1 ? problem(503, "service_unavailable", "x") : json(state.saved);
    });
    const { dialog } = await openDialog();
    write(nameIn(dialog), "Otra");
    await save(dialog);
    const alert = (await within(dialog).findByText(ERRORS.uncertain)).closest("[role=alert]");
    expect(alert).toHaveClass("MuiAlert-colorWarning");
    expect(screen.queryByText(TEXTS.saved)).toBeNull();

    // It is saved as it is sent: nobody else's change, so no warning about one.
    await save(dialog);
    expect(await screen.findByText(TEXTS.saved)).toBeVisible();
  });

  it("test_RF_INT_04_one_request_per_double_click_and_not_closable_in_flight", async () => {
    let answer: (response: Response) => void = () => undefined;
    server(EDITABLE, () => new Promise<Response>((resolve) => (answer = resolve)));
    const { dialog } = await openDialog();
    write(nameIn(dialog), "Otra");
    const form = dialog.querySelector("form")!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    await waitFor(() => expect(patches()).toHaveLength(1));
    expect(await within(dialog).findByText(TEXTS.saving)).toBeVisible();

    expect(within(dialog).getByRole("button", { name: TEXTS.cancel })).toBeDisabled();
    await userEvent.keyboard("{Escape}");
    fireEvent.click(document.querySelector(".MuiDialog-container")!);
    expect(dialog).toBeVisible();

    await act(async () => answer(json(EDITABLE)));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(patches()).toHaveLength(1);
  });

  it("test_RF_INT_04_a_value_changed_meanwhile_is_not_written_over_without_saying", async () => {
    const state = server();
    const { dialog } = await openDialog();
    write(legendIn(dialog), "La mía");
    state.saved = withConfiguration({ legend: "La de otra persona", notify: true }, "Renombrada");
    await save(dialog);

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(TEXTS.moved);
    expect(alert).toHaveTextContent("Leyenda: La de otra persona");
    expect(alert).not.toHaveTextContent("Avisar");
    expect(alert).toHaveClass("MuiAlert-colorWarning");
    await waitFor(() => expect(alert).toHaveFocus());
    expect(patches()).toHaveLength(0);
    // What was not touched follows what is saved now; what was, stays.
    expect(nameIn(dialog)).toHaveValue("Renombrada");
    expect(legendIn(dialog)).toHaveValue("La mía");
    expect(within(dialog).getByRole("combobox", { name: /Avisar/ })).toHaveTextContent("Sí");

    await save(dialog);
    await screen.findByText(TEXTS.saved);
    expect(await bodies()).toEqual([{ configuration: { legend: "La mía", notify: true } }]);
  });

  it("test_RF_INT_04_a_name_changed_meanwhile_is_said_too", async () => {
    const state = server();
    const { dialog } = await openDialog();
    write(nameIn(dialog), "La mía");
    state.saved = { ...EDITABLE, name: "Renombrada" };
    await save(dialog);
    expect(await within(dialog).findByText(`${TEXTS.name}: Renombrada`)).toBeVisible();
    expect(patches()).toHaveLength(0);
  });

  it("test_RF_INT_04_nothing_is_sent_if_the_current_values_cannot_be_read", async () => {
    server();
    const { dialog } = await openDialog();
    write(nameIn(dialog), "Otra");
    const answers = network.respond;
    network.respond = (request) =>
      pathOf(request) === DETAIL ? problem(503, "service_unavailable", "x") : answers(request);
    await save(dialog);
    expect(await within(dialog).findByText(ERRORS.unread)).toBeVisible();
    expect(patches()).toHaveLength(0);
  });

  it.each([
    ["the provider is gone", () => json([]), TEXTS.providerGone],
    [
      "its configuration has a secret",
      () => {
        const configuration = [fieldSpec({ name: "legend", label: "Leyenda", secret: true })];
        return json([{ ...PROVIDER, fields: { ...PROVIDER.fields, configuration } }]);
      },
      TEXTS.secretConfiguration,
    ],
  ])("test_RN_INT_04_only_the_name_can_be_changed_when_%s", async (_, catalog, hint) => {
    server(EDITABLE, undefined, { catalog });
    const { dialog } = await openDialog();
    expect(within(dialog).getByText(hint)).toBeVisible();
    expect(within(dialog).queryByLabelText(/Leyenda/)).toBeNull();
    write(nameIn(dialog), "Otra");
    await save(dialog);
    await screen.findByText(TEXTS.saved);
    expect(await bodies()).toEqual([{ name: "Otra" }]);
  });

  it("test_RF_INT_04_loading_and_failed_catalog_offer_no_form", async () => {
    let answer: Respond = () => new Promise<Response>(() => undefined);
    server(EDITABLE, undefined, { catalog: (request) => answer(request) });
    const { client } = await page();
    await userEvent.click(screen.getByRole("button", { name: TEXTS.edit }));
    const dialog = await screen.findByRole("dialog", { name: TEXTS.title });
    expect(within(dialog).getByText(TEXTS.loadingFields)).toBeVisible();
    expect(within(dialog).queryByLabelText(/Nombre/)).toBeNull();

    answer = () => problem(503, "service_unavailable", "Catálogo caído");
    await act(() => client.resetQueries({ queryKey: providerCatalogQueryKey(ACME.id) }));
    expect(await within(dialog).findByText("Catálogo caído")).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: TEXTS.save })).toBeNull();

    answer = () => json([PROVIDER]);
    await userEvent.click(within(dialog).getByRole("button", { name: "Reintentar" }));
    expect(await within(dialog).findByLabelText(/Nombre/)).toHaveValue("Mostrador");
  });

  it("test_RN_INT_09_changing_company_drops_the_dialog", async () => {
    server();
    const { dialog, again } = await openDialog();
    write(nameIn(dialog), "Otra");
    network.respond = detailBackend({ shown: () => problem(404, "not_found", "x") });
    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(BETA.id));
    again();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(patches()).toHaveLength(0);
  });
});
