import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { json, problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import type { Integration } from "../hooks/useIntegrations";
import { EDIT_ERROR_TEXTS as ERRORS } from "../lib/edit-integration-errors";
import { fieldSpec } from "../lib/schema.test-helpers";
import { pathOf } from "./create-integration.test-helpers";
import { EDIT_TEXTS as TEXTS } from "./EditIntegrationForm";
import { DETAIL, detail, detailBackend, ID, PROVIDER } from "./integration-detail.test-helpers";
import { IntegrationDetailScreen } from "./IntegrationDetailScreen";
import { management } from "./integrations.test-helpers";

// "Editar" over what the form does not know: saved data its schema does not declare, a stale catalog
// and what another person changed (RF-INT-04, Q-450 a), design.md §6.1), inside the real detail,
// through the real api-client against a fake BFF.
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

async function openDialog() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 30_000 } },
  });
  render(
    <QueryClientProvider client={client}>
      <IntegrationDetailScreen integrationId={ID} />
    </QueryClientProvider>,
  );
  await screen.findByText("Leyenda");
  await userEvent.click(screen.getByRole("button", { name: TEXTS.edit }));
  return screen.findByRole("dialog", { name: TEXTS.title });
}

const field = (dialog: HTMLElement, label: RegExp) =>
  within(dialog).getByLabelText<HTMLInputElement>(label);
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

const OLD = { legend: "Tienda", notify: false, old_key: "valor-viejo" };
const accept = (dialog: HTMLElement) =>
  userEvent.click(within(dialog).getByRole("checkbox", { name: /old_key/ }));

describe("EditIntegrationDialog over unknown data (RF-INT-04)", { timeout: LONG_TEST }, () => {
  it("test_RF_INT_04_saved_data_out_of_the_schema_is_not_erased_without_accepting_it", async () => {
    server(withConfiguration(OLD));
    const dialog = await openDialog();
    await within(dialog).findByLabelText(/Nombre/);
    write(legendIn(dialog), "Sucursal");
    await save(dialog);

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(TEXTS.discard);
    expect(alert).toHaveTextContent("old_key");
    // Without its schema nobody knows if it is a secret.
    expect(dialog).not.toHaveTextContent("valor-viejo");
    expect(alert).toHaveClass("MuiAlert-colorWarning");
    // A second press, or a double click, accepts nothing.
    await save(dialog);
    expect(patches()).toHaveLength(0);

    await accept(dialog);
    await save(dialog);
    await screen.findByText(TEXTS.saved);
    expect(await bodies()).toEqual([{ configuration: { legend: "Sucursal", notify: false } }]);
  });

  it("test_RF_INT_04_renaming_asks_nothing_and_keeps_that_data", async () => {
    server(withConfiguration(OLD));
    const dialog = await openDialog();
    write(await within(dialog).findByLabelText(/Nombre/), "Otra");
    await save(dialog);
    await screen.findByText(TEXTS.saved);
    expect(await bodies()).toEqual([{ name: "Otra" }]);
  });

  it("test_RF_INT_04_such_data_found_right_before_saving_is_asked_for_too", async () => {
    const state = server(withConfiguration(OLD));
    const dialog = await openDialog();
    await within(dialog).findByLabelText(/Nombre/);
    write(legendIn(dialog), "Sucursal");
    await save(dialog);
    await accept(dialog);
    // What was accepted is not what is there now.
    state.saved = withConfiguration({ ...OLD, new_key: "valor-nuevo" });
    await save(dialog);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(TEXTS.moved);
    await save(dialog);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("new_key");
    expect(within(dialog).getByRole("checkbox")).not.toBeChecked();
    expect(patches()).toHaveLength(0);
    expect(dialog).not.toHaveTextContent("valor-");

    await accept(dialog);
    await save(dialog);
    await screen.findByText(TEXTS.saved);
    expect(patches()).toHaveLength(1);
  });

  it("test_RF_INT_04_such_data_is_asked_for_even_if_the_detail_could_not_be_read_again", async () => {
    const state = server(withConfiguration(OLD));
    const dialog = await openDialog();
    await within(dialog).findByLabelText(/Nombre/);
    write(legendIn(dialog), "Sucursal");
    await save(dialog);
    await accept(dialog);
    state.saved = withConfiguration({ ...OLD, new_key: "valor-nuevo" });
    const answers = network.respond;
    let reads = 0;
    // 1: before saving. 2: the detail behind, which fails. 3: before saving again.
    network.respond = (request) =>
      request.method === "GET" && pathOf(request) === DETAIL && ++reads === 2
        ? problem(503, "service_unavailable", "x")
        : answers(request);
    await save(dialog);
    await within(dialog).findByText(TEXTS.moved);
    await vi.waitFor(() => expect(reads).toBe(2));
    await save(dialog);
    expect(await within(dialog).findByRole("checkbox", { name: /new_key/ })).not.toBeChecked();
    expect(patches()).toHaveLength(0);
  });

  it("test_RF_INT_04_the_catalog_is_read_again_on_opening", async () => {
    const { fields } = PROVIDER;
    const added = fieldSpec({ name: "old_key", label: "Campo nuevo", required: false });
    const configuration = [...fields.configuration, added];
    let catalog: Respond = () => json([PROVIDER]);
    server(withConfiguration(OLD), undefined, { catalog: (request) => catalog(request) });
    let answer: (response: Response) => void = () => undefined;
    const opening = openDialog();
    await screen.findByText("Leyenda");
    catalog = () => new Promise<Response>((resolve) => (answer = resolve));
    const dialog = await opening;
    // Not with the schema the detail had read.
    expect(within(dialog).getByText(TEXTS.loadingFields)).toBeVisible();
    expect(within(dialog).queryByLabelText(/Leyenda/)).toBeNull();
    answer(json([{ ...PROVIDER, fields: { ...fields, configuration } }]));
    expect(await within(dialog).findByLabelText(/Campo nuevo/)).toHaveValue("valor-viejo");
  });

  it("test_RF_INT_04_a_failed_reading_of_the_catalog_does_not_use_the_old_one", async () => {
    let catalog: Respond = () => json([PROVIDER]);
    server(EDITABLE, undefined, { catalog: (request) => catalog(request) });
    const opening = openDialog();
    await screen.findByText("Leyenda");
    catalog = () => problem(503, "service_unavailable", "Catálogo caído");
    const dialog = await opening;
    expect(await within(dialog).findByText("Catálogo caído")).toBeVisible();
    expect(within(dialog).queryByLabelText(/Nombre/)).toBeNull();
  });

  it("test_RF_INT_04_after_an_unknown_outcome_no_text_says_nothing_was_saved", async () => {
    const state = server(EDITABLE, () => {
      state.saved = withConfiguration({ legend: "Mía", notify: true });
      return problem(503, "service_unavailable", "x");
    });
    const dialog = await openDialog();
    await within(dialog).findByLabelText(/Nombre/);
    write(legendIn(dialog), "Mía");
    await save(dialog);
    await within(dialog).findByText(ERRORS.uncertain);
    await save(dialog);
    const alert = await within(dialog).findByText(TEXTS.moved);
    expect(alert).toBeVisible();
    for (const text of [TEXTS.moved, ERRORS.unread, ERRORS.notSaved, ERRORS.invalid]) {
      expect(text).not.toMatch(/no se guardó nada/i);
    }
  });
});
