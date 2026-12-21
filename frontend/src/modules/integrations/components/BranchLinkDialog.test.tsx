import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import BranchDetailPage from "@/app/(dashboard)/configuracion/sucursales/[id]/page";
import { CENTRO, json, problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { LINK_ERROR_TEXTS as ERRORS } from "../lib/branch-link-errors";
import { LINK_FORM_ERRORS } from "../lib/branch-link-form";
import { SCHEMA_FIELD_ERRORS } from "../lib/schema-to-zod";
import {
  BRANCH,
  branchBackend,
  branchLink,
  choose,
  fillArea,
  LINKS,
  MANAGED,
  openLinkDialog,
  pickIntegration,
  pickMode,
  PLAIN,
  STORES,
  submitLink,
} from "./branch-detail.test-helpers";
import { BRANCH_LINK_DIALOG_TEXTS as TEXTS } from "./BranchLinkDialog";
import { BRANCH_LINKS_TEXTS as PANEL } from "./BranchLinksPanel";
import { pathOf } from "./create-integration.test-helpers";

// "Vincular integración" (RF-INT-10, RN-INT-23, Q-438, design.md §3.9, §4.6, §6.1) inside the real
// detail of the branch, against a fake BFF.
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

const sent = (method: string, path: string) =>
  network.requests.filter((request) => request.method === method && pathOf(request) === path);

async function open(respond: Respond, id: string = CENTRO.id) {
  network.respond = respond;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const page = await BranchDetailPage({ params: Promise.resolve({ id }) });
  render(<QueryClientProvider client={client}>{page}</QueryClientProvider>);
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  network.requests.length = 0;
});

const POST = `POST ${LINKS}`;
const created = () => json(branchLink(), 201);
const bodies = () => Promise.all(sent("POST", LINKS).map((request) => request.json()));
const closed = () => waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

async function readyToCreate(post: Respond) {
  await open(branchBackend({ routes: { [POST]: post } }));
  const dialog = await openLinkDialog();
  await pickIntegration(dialog, MANAGED.name);
  await pickMode(dialog, TEXTS.modes.create);
  await fillArea(dialog);
  return dialog;
}

async function readyToImport(stores: Respond) {
  await open(branchBackend({ routes: { [POST]: created, [`GET ${STORES}`]: stores } }));
  const dialog = await openLinkDialog();
  await pickIntegration(dialog, MANAGED.name);
  await pickMode(dialog, TEXTS.modes.import);
  return dialog;
}

describe("BranchLinkDialog (RF-INT-10, RN-INT-23, design.md §4.6)", () => {
  it("test_RN_INT_23_with_pos_management_it_creates_or_imports_the_store", async () => {
    const dialog = await readyToCreate(created);
    expect(within(dialog).getByRole("radio", { name: TEXTS.modes.import })).toBeInTheDocument();
    expect(within(dialog).queryByRole("radio", { name: TEXTS.modes.manual })).toBeNull();
    expect(within(dialog).queryByRole("radio", { name: TEXTS.modes.none })).toBeNull();
    const before = sent("GET", LINKS).length;
    await submitLink(dialog);

    await closed();
    expect(screen.getByText(PANEL.linked)).toBeVisible();
    const body = { branch_id: CENTRO.id, integration_id: MANAGED.id, store_mode: "create" };
    expect(await bodies()).toEqual([{ ...body, data: { area: "Planta baja" } }]);
    expect(sent("GET", STORES)).toHaveLength(0);
    await waitFor(() => expect(sent("GET", LINKS).length).toBeGreaterThan(before));
  });

  it("test_Q_438_without_pos_management_the_reference_is_by_hand_or_none", async () => {
    await open(branchBackend({ routes: { [POST]: created } }));
    const dialog = await openLinkDialog();
    await pickIntegration(dialog, PLAIN.name);
    expect(
      await within(dialog).findByRole("radio", { name: TEXTS.modes.none }),
    ).toBeInTheDocument();
    expect(within(dialog).queryByRole("radio", { name: TEXTS.modes.create })).toBeNull();
    expect(within(dialog).queryByRole("radio", { name: TEXTS.modes.import })).toBeNull();

    // Nothing is chosen for the person, and a reference is required once it is said to have one.
    await submitLink(dialog);
    expect(await within(dialog).findByText(LINK_FORM_ERRORS.mode)).toBeVisible();
    await pickMode(dialog, TEXTS.modes.manual);
    await submitLink(dialog);
    const ref = within(dialog).getByRole("textbox", { name: new RegExp(TEXTS.reference) });
    await waitFor(() => expect(ref).toHaveAccessibleDescription(LINK_FORM_ERRORS.reference));
    expect(sent("POST", LINKS)).toHaveLength(0);
    await userEvent.type(ref, "  local-9 ");
    await submitLink(dialog);

    await closed();
    expect((await bodies())[0]).toMatchObject({ store_mode: "manual", store_ref: "local-9" });
  });

  it("test_Q_438_without_a_reference_none_is_sent", async () => {
    await open(branchBackend({ routes: { [POST]: created } }));
    const dialog = await openLinkDialog();
    await pickIntegration(dialog, PLAIN.name);
    await pickMode(dialog, TEXTS.modes.manual);
    const ref = within(dialog).getByRole("textbox", { name: new RegExp(TEXTS.reference) });
    await userEvent.type(ref, "dropped");
    await pickMode(dialog, TEXTS.modes.none);
    await submitLink(dialog);
    await closed();
    const [body] = await bodies();
    expect(body).toMatchObject({ store_mode: "none" });
    expect(body).not.toHaveProperty("store_ref");
  });

  it("test_Q_444_the_stores_are_asked_for_on_a_press_once_and_imported", async () => {
    let answer: (response: Response) => void = () => undefined;
    const dialog = await readyToImport(
      () => new Promise<Response>((resolve) => (answer = resolve)),
    );
    expect(sent("GET", STORES)).toHaveLength(0);
    const search = within(dialog).getByRole("button", { name: TEXTS.search });
    fireEvent.click(search);
    fireEvent.click(search);
    await waitFor(() => expect(sent("GET", STORES)).toHaveLength(1));
    act(() => answer(json([{ ref: "store-1", name: "Local del centro" }])));

    await choose(dialog, TEXTS.store, "Local del centro");
    await fillArea(dialog);
    await submitLink(dialog);
    await closed();
    expect((await bodies())[0]).toMatchObject({ store_mode: "import", store_ref: "store-1" });
    // Not even after linking, when the integrations are read again.
    expect(sent("GET", STORES)).toHaveLength(1);
  });

  it("test_Q_444_looking_again_asks_once_and_another_mode_drops_the_chosen_store", async () => {
    const stores = () => json([{ ref: "store-1", name: "Local del centro" }]);
    const dialog = await readyToImport(stores);
    const search = within(dialog).getByRole("button", { name: TEXTS.search });
    await userEvent.click(search);
    await choose(dialog, TEXTS.store, "Local del centro");
    // Both before the button is drawn as busy.
    act(() => {
      search.click();
      search.click();
    });
    await waitFor(() => expect(search).toBeEnabled());
    expect(sent("GET", STORES)).toHaveLength(2);

    await choose(dialog, TEXTS.store, "Local del centro");
    await fillArea(dialog);
    await pickMode(dialog, TEXTS.modes.create);
    await pickMode(dialog, TEXTS.modes.import);
    await submitLink(dialog);
    expect(await within(dialog).findByText(LINK_FORM_ERRORS.store)).toBeVisible();
    expect(within(dialog).getByRole("button", { name: TEXTS.search })).toHaveFocus();
    expect(sent("POST", LINKS)).toHaveLength(0);
  });

  const raw = { title: "raw-title", status: 429, code: "throttled", type: "about:blank" };
  it.each([
    ["none", () => json([]), TEXTS.noStores],
    [
      "throttled",
      () =>
        new Response(JSON.stringify(raw), {
          status: 429,
          headers: { "content-type": "application/problem+json", "retry-after": "12" },
        }),
      ERRORS.wait(12),
    ],
    [
      "too_many",
      () => problem(409, "provider_rejected", "raw-title", { reason: "too_many_resources" }),
      ERRORS.rejected.too_many_resources,
    ],
    ["no_network", () => Promise.reject(new TypeError("raw-network")), ERRORS.lookup],
  ])("test_Q_444_a_list_with_%s_says_so_and_is_not_asked_again", async (_case, stores, text) => {
    const dialog = await readyToImport(stores);
    await userEvent.click(within(dialog).getByRole("button", { name: TEXTS.search }));
    expect(await within(dialog).findByText(text)).toBeVisible();
    expect(dialog).not.toHaveTextContent(/raw-|too_many/);
    // Importing needs one of the list.
    await submitLink(dialog);
    expect(await within(dialog).findByText(LINK_FORM_ERRORS.store)).toBeVisible();
    expect(sent("POST", LINKS)).toHaveLength(0);
    expect(sent("GET", STORES)).toHaveLength(1);
  });

  it("test_Q_431_only_what_can_be_linked_is_offered", async () => {
    const integrations = [
      MANAGED,
      { ...PLAIN, id: "other-1", name: "Inactiva", status: "inactive" as const },
      { ...PLAIN, id: "other-2", name: "Sin proveedor", provider_available: false },
      PLAIN,
    ];
    // One link per pair, also a deactivated one (Q-429): that one is reactivated, not created.
    const links = [branchLink({ is_active: false, allowed_actions: [] })];
    await open(branchBackend({ integrations, links }));
    const dialog = await openLinkDialog();
    await userEvent.click(within(dialog).getByRole("combobox"));
    const options = await screen.findAllByRole("option");
    expect(options).toHaveLength(1);
    expect(options[0]).toHaveTextContent(PLAIN.name);
  });

  it("test_Q_431_with_nothing_to_link_it_says_so", async () => {
    await open(branchBackend({ integrations: [] }));
    const dialog = await openLinkDialog();
    expect(within(dialog).getByText(TEXTS.noIntegrations)).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: TEXTS.save })).toBeNull();
  });

  it("test_RF_INT_10_one_request_and_it_cannot_be_closed_meanwhile", async () => {
    let answer: (response: Response) => void = () => undefined;
    const dialog = await readyToCreate(
      () => new Promise<Response>((resolve) => (answer = resolve)),
    );
    const save = within(dialog).getByRole("button", { name: TEXTS.save });
    fireEvent.click(save);
    fireEvent.click(save);
    await waitFor(() =>
      expect(within(dialog).getByRole("status")).toHaveTextContent(TEXTS.sending),
    );

    expect(within(dialog).getByRole("button", { name: TEXTS.cancel })).toBeDisabled();
    fireEvent.keyDown(within(dialog).getByRole("heading", { name: TEXTS.title }), {
      key: "Escape",
    });
    // A closing dialog stays mounted while it fades: what tells is whether it ends up gone.
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(screen.getByRole("dialog")).toBeVisible();
    act(() => answer(created()));
    await closed();
    expect(sent("POST", LINKS)).toHaveLength(1);
  });

  it("test_RN_INT_23_a_field_the_backend_refuses_is_said_under_it", async () => {
    const errors = [{ field: "data.area", code: "invalid", message: "raw-message" }];
    const dialog = await readyToCreate(() =>
      problem(400, "validation_error", "raw-title", { errors }),
    );
    await submitLink(dialog);
    const area = within(dialog).getByLabelText(/Zona del vínculo/);
    const text = SCHEMA_FIELD_ERRORS.invalid("Zona del vínculo");
    await waitFor(() => expect(area).toHaveAccessibleDescription(text));
    await waitFor(() => expect(area).toHaveFocus());
    expect(area).toHaveValue("Planta baja");
    expect(dialog).not.toHaveTextContent(/raw-/);
  });

  it.each([
    ["integration_inactive", ERRORS.inactive.integration_inactive],
    ["branch_inactive", ERRORS.inactive.branch_inactive],
  ])("test_AC_INT_46_resource_inactive_%s_only_closes", async (reason, text) => {
    const refused = () => problem(409, "resource_inactive", "raw-title", { reason });
    const dialog = await readyToCreate(refused);
    const before = sent("GET", BRANCH).length;
    await submitLink(dialog);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(text);
    expect(within(dialog).queryByRole("button", { name: TEXTS.save })).toBeNull();
    expect(dialog).not.toHaveTextContent(/raw-|_inactive/);
    // What the screen showed was old: the branch is read again.
    await waitFor(() => expect(sent("GET", BRANCH).length).toBeGreaterThan(before));
  });

  it("test_RF_INT_10_a_conflict_after_an_uncertain_answer_does_not_invite_to_repeat", async () => {
    let calls = 0;
    const dialog = await readyToCreate(() =>
      ++calls === 1
        ? Promise.reject(new TypeError("raw-network"))
        : problem(409, "conflict", "raw-title"),
    );
    await submitLink(dialog);
    expect(await within(dialog).findByText(ERRORS.uncertain.create)).toBeVisible();
    expect(screen.queryByText(PANEL.linked)).toBeNull();
    await submitLink(dialog);

    expect(await within(dialog).findByText(ERRORS.maybeDone.create)).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: TEXTS.save })).toBeNull();
  });

  it("test_RF_INT_10_an_uncertain_answer_is_remembered_after_picking_another_one", async () => {
    let calls = 0;
    const dialog = await readyToCreate(() =>
      ++calls === 1
        ? Promise.reject(new TypeError("raw-network"))
        : problem(409, "conflict", "raw-title"),
    );
    await submitLink(dialog);
    await within(dialog).findByText(ERRORS.uncertain.create);
    // Of that integration only: with the other one a conflict is just a conflict.
    await pickIntegration(dialog, PLAIN.name);
    await pickMode(dialog, TEXTS.modes.none);
    await submitLink(dialog);
    expect(await within(dialog).findByText(ERRORS.conflict)).toBeVisible();

    await pickIntegration(dialog, MANAGED.name);
    await pickMode(dialog, TEXTS.modes.create);
    await fillArea(dialog);
    await submitLink(dialog);
    expect(await within(dialog).findByText(ERRORS.maybeDone.create)).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: TEXTS.save })).toBeNull();
  });

  it("test_RF_INT_10_the_picked_integration_stays_when_it_is_not_offered_any_more", async () => {
    // The link was made and only its answer got lost: the integration has one now.
    const dialog = await readyToCreate(() => {
      network.respond = branchBackend({ links: [branchLink()] });
      return Promise.reject(new TypeError("raw-network"));
    });
    await submitLink(dialog);
    expect(await within(dialog).findByText(ERRORS.uncertain.create)).toBeVisible();
    await screen.findByRole("listitem", { name: MANAGED.name, hidden: true });
    expect(within(dialog).getByRole("combobox")).toHaveTextContent(MANAGED.name);
    expect(within(dialog).getByText(ERRORS.uncertain.create)).toBeVisible();
  });

  it("test_RF_INT_10_a_2xx_out_of_the_contract_is_not_linked", async () => {
    const dialog = await readyToCreate(() => json({}, 201));
    await submitLink(dialog);
    expect(await within(dialog).findByText(ERRORS.uncertain.create)).toBeVisible();
    expect(screen.queryByText(PANEL.linked)).toBeNull();
  });
});
