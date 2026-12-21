import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import BranchDetailPage from "@/app/(dashboard)/configuracion/sucursales/[id]/page";
import { ORGANIZATION_HEADER } from "@/lib/api-client";
import { CENTRO, json, problem } from "@/modules/tenancy/components/branches.test-helpers";
import {
  ACME,
  activeOrganizationResult,
  BETA,
} from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { REGISTER_ERROR_TEXTS as ERRORS } from "../lib/cash-register-errors";
import { REGISTER_FORM_ERRORS as FORM } from "../lib/cash-register-form";
import { connectionReasonText } from "../lib/connection-messages";
import {
  branchBackend,
  branchLink,
  cashRegister,
  choose,
  MANAGED,
  pickMode,
  PLAIN,
  REGISTER_CREATORS,
  REGISTERS,
} from "./branch-detail.test-helpers";
import { CASH_REGISTER_DIALOG_TEXTS as TEXTS } from "./CashRegisterDialog";
import { CASH_REGISTERS_TEXTS as TABLE } from "./CashRegistersTable";
import { pathOf } from "./create-integration.test-helpers";

// "Crear caja" and "Editar caja" (RF-INT-09, RN-INT-12, Q-438, Q-441, Q-442, Q-446, design.md §3.9,
// §4.6, §6.1) inside the real detail of the branch, against a fake BFF.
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

const screenOf = () => BranchDetailPage({ params: Promise.resolve({ id: CENTRO.id }) });

async function open(respond: Respond) {
  network.respond = respond;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const tree = async () => (
    <QueryClientProvider client={client}>{await screenOf()}</QueryClientProvider>
  );
  const { rerender } = render(await tree());
  return { again: async () => rerender(await tree()) };
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  network.requests.length = 0;
});

const LINK = branchLink();
const PLAIN_LINK = branchLink({ integration_id: PLAIN.id, store_ref: "", store_origin: "none" });
const POS = `/api/branch-links/${LINK.id}/provider-pos/`;
const POST = `POST ${REGISTERS}`;
const created = () => json(cashRegister(), 201);
const mostrador = () => json([{ ref: "pos-1", name: "Mostrador" }]);
const bodies = (method: string, path: string) =>
  Promise.all(sent(method, path).map((request) => request.json()));
const closed = () => waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
const nameIn = (dialog: HTMLElement) =>
  within(dialog).getByRole("textbox", { name: new RegExp(`^${TEXTS.name}`) });
const press = (dialog: HTMLElement, name: string) =>
  userEvent.click(within(dialog).getByRole("button", { name }));
const submit = (dialog: HTMLElement) => press(dialog, TEXTS.save);

async function openDialog(routes: Record<string, Respond>, link = LINK) {
  await open(branchBackend({ links: [link], allowed: REGISTER_CREATORS, routes }));
  await userEvent.click(await screen.findByRole("button", { name: TABLE.create }));
  return screen.findByRole("dialog", { name: TEXTS.title });
}

async function readyToCreate(post: Respond) {
  const dialog = await openDialog({ [POST]: post });
  await userEvent.type(nameIn(dialog), " Caja 1 ");
  await pickMode(dialog, TEXTS.modes.create);
  return dialog;
}

async function readyToImport(pos: Respond, post: Respond = created) {
  const dialog = await openDialog({ [POST]: post, [`GET ${POS}`]: pos });
  await userEvent.type(nameIn(dialog), "Caja 1");
  await pickMode(dialog, TEXTS.modes.import);
  return dialog;
}

describe("CashRegisterDialog (RF-INT-09, RN-INT-12, design.md §4.6)", () => {
  it("test_RN_INT_12_with_pos_management_it_creates_or_imports", async () => {
    const dialog = await readyToCreate(created);
    expect(within(dialog).getByRole("radio", { name: TEXTS.modes.import })).toBeInTheDocument();
    expect(within(dialog).queryByRole("radio", { name: TEXTS.modes.manual })).toBeNull();
    expect(within(dialog).queryByRole("textbox", { name: new RegExp(TEXTS.reference) })).toBeNull();
    const before = sent("GET", REGISTERS).length;
    await submit(dialog);

    await closed();
    expect(screen.getByText(TABLE.created)).toBeVisible();
    const target = { branch_id: CENTRO.id, integration_id: MANAGED.id };
    expect(await bodies("POST", REGISTERS)).toEqual([
      { ...target, name: "Caja 1", mode: "create" },
    ]);
    expect(sent("GET", POS)).toHaveLength(0);
    await waitFor(() => expect(sent("GET", REGISTERS).length).toBeGreaterThan(before));
  });

  it("test_Q_438_without_pos_management_it_is_only_linked_by_hand", async () => {
    const dialog = await openDialog({ [POST]: created }, PLAIN_LINK);
    expect(within(dialog).queryByRole("radio")).toBeNull();
    await submit(dialog);
    await waitFor(() => expect(nameIn(dialog)).toHaveAccessibleDescription(FORM.nameRequired));
    const ref = within(dialog).getByRole("textbox", { name: new RegExp(TEXTS.reference) });
    expect(ref).toHaveAccessibleDescription(FORM.reference);
    expect(sent("POST", REGISTERS)).toHaveLength(0);
    await userEvent.type(nameIn(dialog), "Caja feria");
    await userEvent.type(ref, "  local-9 ");
    await submit(dialog);

    await closed();
    expect((await bodies("POST", REGISTERS))[0]).toEqual({
      branch_id: CENTRO.id,
      integration_id: PLAIN.id,
      name: "Caja feria",
      mode: "manual",
      provider_ref: "local-9",
    });
  });

  it("test_RN_INT_12_no_mode_is_chosen_for_the_person", async () => {
    const dialog = await openDialog({});
    await userEvent.type(nameIn(dialog), "Caja 1");
    await submit(dialog);
    expect(await within(dialog).findByText(FORM.mode)).toBeVisible();
    expect(sent("POST", REGISTERS)).toHaveLength(0);
  });

  it("test_Q_444_the_pos_are_asked_for_on_a_press_once_and_imported", async () => {
    let answer: (response: Response) => void = () => undefined;
    const dialog = await readyToImport(
      () => new Promise<Response>((resolve) => (answer = resolve)),
    );
    expect(sent("GET", POS)).toHaveLength(0);
    const search = within(dialog).getByRole("button", { name: TEXTS.search });
    act(() => {
      search.click();
      search.click();
    });
    await waitFor(() => expect(sent("GET", POS)).toHaveLength(1));
    act(() => answer(mostrador()));
    await choose(dialog, TEXTS.pos, "Mostrador");
    await submit(dialog);

    await closed();
    expect((await bodies("POST", REGISTERS))[0]).toMatchObject({
      mode: "import",
      provider_ref: "pos-1",
    });
    // Not even after creating it, when the integrations are read again.
    expect(sent("GET", POS)).toHaveLength(1);
  });

  it("test_RN_INT_12_another_mode_drops_the_chosen_pos", async () => {
    const dialog = await readyToImport(mostrador);
    await press(dialog, TEXTS.search);
    await choose(dialog, TEXTS.pos, "Mostrador");
    await pickMode(dialog, TEXTS.modes.create);
    await pickMode(dialog, TEXTS.modes.import);
    await submit(dialog);
    expect(await within(dialog).findByText(FORM.pos)).toBeVisible();
    expect(sent("POST", REGISTERS)).toHaveLength(0);
  });

  it.each([
    ["none", () => json([]), TEXTS.noPos],
    [
      "too_many",
      () => problem(409, "provider_rejected", "raw-title", { reason: "too_many_resources" }),
      connectionReasonText("too_many_resources"),
    ],
    ["no_network", () => Promise.reject(new TypeError("raw-network")), ERRORS.lookup],
  ])("test_Q_446_a_list_with_%s_says_so_and_is_not_asked_again", async (_case, pos, text) => {
    const dialog = await readyToImport(pos);
    await press(dialog, TEXTS.search);
    expect(await within(dialog).findByText(text)).toBeVisible();
    expect(dialog).not.toHaveTextContent(/raw-|too_many/);
    await submit(dialog);
    expect(await within(dialog).findByText(FORM.pos)).toBeVisible();
    expect(within(dialog).getByRole("button", { name: TEXTS.search })).toHaveFocus();
    expect(sent("POST", REGISTERS)).toHaveLength(0);
    expect(sent("GET", POS)).toHaveLength(1);
  });

  it.each([
    ["create", ERRORS.conflict.create],
    ["import", ERRORS.conflict.import],
  ] as const)(
    "test_RF_INT_09_a_conflict_in_%s_explains_the_renamed_register",
    async (mode, text) => {
      const conflict = () => problem(409, "conflict", "raw-title", { detail: "raw-detail" });
      const importing = mode === "import";
      const dialog = await (importing
        ? readyToImport(mostrador, conflict)
        : readyToCreate(conflict));
      if (importing) {
        await press(dialog, TEXTS.search);
        await choose(dialog, TEXTS.pos, "Mostrador");
      }
      await submit(dialog);
      const alert = await within(dialog).findByRole("alert");
      expect(alert).toHaveTextContent(text);
      expect(alert).toHaveClass("MuiAlert-colorError");
      expect(dialog).not.toHaveTextContent(/raw-/);
      expect(within(dialog).getByRole("button", { name: TEXTS.save })).toBeEnabled();
    },
  );

  it("test_Q_441_a_name_with_nothing_to_send_is_said_under_it", async () => {
    const errors = [{ field: "name", code: "invalid", message: "raw-message" }];
    const dialog = await readyToCreate(() =>
      problem(400, "validation_error", "raw-title", { errors }),
    );
    await submit(dialog);
    const name = nameIn(dialog);
    await waitFor(() => expect(name).toHaveAccessibleDescription(ERRORS.nameInvalid));
    await waitFor(() => expect(name).toHaveFocus());
    expect(dialog).not.toHaveTextContent(/raw-/);
  });

  it("test_Q_442_a_link_without_a_store_only_closes", async () => {
    const errors = [{ field: "mode", code: "not_available", message: "raw-message" }];
    const dialog = await readyToCreate(() =>
      problem(400, "validation_error", "raw-title", { errors }),
    );
    await submit(dialog);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(ERRORS.modeGone);
    expect(within(dialog).queryByRole("button", { name: TEXTS.save })).toBeNull();
    expect(dialog).not.toHaveTextContent(/raw-/);
  });

  it("test_RF_INT_09_the_refusal_stays_when_the_link_turns_out_inactive", async () => {
    // The answer makes the screen read again, and the link is not active any more.
    const dialog = await readyToCreate(() => {
      const links = [{ ...LINK, is_active: false }];
      network.respond = branchBackend({ links, allowed: REGISTER_CREATORS });
      return problem(409, "branch_link_required", "raw-title", { reason: "inactive" });
    });
    await submit(dialog);
    expect(await within(dialog).findByText(ERRORS.linkRequired)).toBeVisible();
    await waitFor(() => expect(screen.queryByText(TABLE.empty)).toBeNull());
    expect(within(dialog).getByText(ERRORS.linkRequired)).toBeVisible();
    await press(dialog, TEXTS.close);
    await closed();
  });

  it("test_RF_INT_09_a_conflict_after_an_unknown_outcome_does_not_invite_to_repeat", async () => {
    let calls = 0;
    const dialog = await readyToCreate(() =>
      ++calls === 1
        ? Promise.reject(new TypeError("raw-network"))
        : problem(409, "conflict", "raw-title"),
    );
    await submit(dialog);
    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(ERRORS.uncertain.create);
    await waitFor(() => expect(alert).toHaveFocus());
    expect(alert).toHaveClass("MuiAlert-colorWarning");
    expect(screen.queryByText(TABLE.created)).toBeNull();
    await submit(dialog);
    expect(await within(dialog).findByText(ERRORS.maybeDone.create)).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: TEXTS.save })).toBeNull();
  });

  it("test_RF_INT_09_a_2xx_out_of_the_contract_is_not_created", async () => {
    const dialog = await readyToCreate(() => json({}, 201));
    await submit(dialog);
    expect(await within(dialog).findByText(ERRORS.uncertain.create)).toBeVisible();
    expect(screen.queryByText(TABLE.created)).toBeNull();
  });

  it("test_RF_INT_09_one_request_and_it_cannot_be_closed_meanwhile", async () => {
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
    expect(sent("POST", REGISTERS)).toHaveLength(1);
  });

  it("test_RF_INT_09_edit_changes_only_the_name", async () => {
    const register = cashRegister();
    const route = `${REGISTERS}${register.id}/`;
    let taken = true;
    const patch = () =>
      taken ? problem(409, "conflict", "raw-title") : json({ ...register, name: "Caja 2" });
    const routes = { [`PATCH ${route}`]: patch };
    await open(branchBackend({ links: [LINK], registers: [register], routes }));
    await userEvent.click(await screen.findByRole("button", { name: TABLE.edit }));
    const dialog = await screen.findByRole("dialog", { name: TEXTS.editTitle });
    expect(nameIn(dialog)).toHaveValue("Caja 1");
    expect(dialog).toHaveTextContent(TEXTS.editHint);
    expect(within(dialog).queryByRole("radio")).toBeNull();
    await userEvent.clear(nameIn(dialog));
    await userEvent.type(nameIn(dialog), "Caja 2");
    await press(dialog, TEXTS.saveEdit);
    await waitFor(() => expect(nameIn(dialog)).toHaveAccessibleDescription(ERRORS.nameTaken));
    taken = false;
    await press(dialog, TEXTS.saveEdit);

    await closed();
    expect(screen.getByText(TABLE.renamed)).toBeVisible();
    expect(await bodies("PATCH", route)).toEqual([{ name: "Caja 2" }, { name: "Caja 2" }]);
  });

  it("test_RN_INT_13_changing_company_drops_the_open_dialog", async () => {
    const { again } = await open(branchBackend({ links: [LINK], allowed: REGISTER_CREATORS }));
    await userEvent.click(await screen.findByRole("button", { name: TABLE.create }));
    await screen.findByRole("dialog");
    network.requests.length = 0;
    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(BETA.id));
    await again();

    expect(await screen.findByRole("button", { name: TABLE.create })).toBeVisible();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(sent("GET", REGISTERS)[0]!.headers.get(ORGANIZATION_HEADER)).toBe(BETA.id);
  });
});
