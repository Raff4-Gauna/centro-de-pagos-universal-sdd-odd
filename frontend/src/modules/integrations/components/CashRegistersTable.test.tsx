import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import BranchDetailPage from "@/app/(dashboard)/configuracion/sucursales/[id]/page";
import {
  CENTRO,
  json,
  problem,
  READ_ACTIONS,
} from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { REGISTER_ERROR_TEXTS as ERRORS } from "../lib/cash-register-errors";
import {
  branchBackend,
  branchLink,
  cashRegister,
  MANAGED,
  PLAIN,
  REGISTER_CREATORS,
  REGISTERS,
} from "./branch-detail.test-helpers";
import { BRANCH_LINKS_TEXTS as LINK_TEXTS } from "./BranchLinksPanel";
import { CASH_REGISTERS_TEXTS as TEXTS } from "./CashRegistersTable";
import { CONFIRM_TEXTS as CONFIRM } from "./ConfirmActionDialog";
import { pathOf } from "./create-integration.test-helpers";

// The cash registers of each active link (RF-INT-09, RN-INT-14, RN-INT-25, RN-INT-26, spec §14,
// design.md §3.9, §6.5) inside the real detail of the branch, against a fake BFF.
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

async function open(respond: Respond) {
  network.respond = respond;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const page = await BranchDetailPage({ params: Promise.resolve({ id: CENTRO.id }) });
  render(<QueryClientProvider client={client}>{page}</QueryClientProvider>);
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  network.requests.length = 0;
});

const section = (card: HTMLElement) => within(card).findByRole("region", { name: TEXTS.title });
const cardOf = (name: string) => screen.findByRole("listitem", { name });
const rowOf = async (name: string) => (await screen.findByText(name)).closest("tr")!;
const PLAIN_LINK = branchLink({ integration_id: PLAIN.id, store_ref: "", store_origin: "none" });
const INACTIVE = cashRegister({
  name: "Caja vieja",
  is_active: false,
  is_usable: false,
  deactivated_at: "2026-12-13T12:00:00Z",
  allowed_actions: ["cash_register.update", "cash_register.reactivate"],
});

describe("CashRegistersTable (RF-INT-09, RN-INT-25, design.md §3.9)", () => {
  it("test_RF_INT_09_each_active_link_lists_its_own_registers", async () => {
    const other = cashRegister({
      name: "Caja feria",
      integration_id: PLAIN.id,
      provider_ref: "ref-9",
      origin: "manual",
    });
    const registers = [cashRegister(), INACTIVE, other];
    await open(branchBackend({ links: [branchLink(), PLAIN_LINK], registers }));

    const first = await rowOf("Caja 1");
    const managed = await section(await cardOf(MANAGED.name));
    expect(managed).toContainElement(first);
    expect(first).toHaveTextContent("pos-11");
    expect(first).toHaveTextContent(TEXTS.origins.created);
    expect(within(first).getByText(TEXTS.active)).toBeVisible();
    expect(within(await rowOf("Caja vieja")).getByText(TEXTS.inactive)).toBeVisible();
    expect(managed).not.toHaveTextContent("Caja feria");
    const plain = await section(await cardOf(PLAIN.name));
    expect(plain).toHaveTextContent("Caja feria");
    expect(plain).toHaveTextContent(TEXTS.origins.manual);
    expect(plain).not.toHaveTextContent("Caja 1");
    // Read once for the branch (three pages here), not once per link.
    expect(sent("GET", REGISTERS)).toHaveLength(3);
    const { searchParams } = new URL(sent("GET", REGISTERS)[0]!.url);
    expect(searchParams.get("branch_id")).toBe(CENTRO.id);
  });

  it("test_RN_INT_26_if_it_is_enabled_is_what_the_backend_says", async () => {
    // Everything on the screen looks active: only `is_usable` tells.
    const registers = [cashRegister(), cashRegister({ name: "Caja 2", is_usable: false })];
    await open(branchBackend({ links: [branchLink()], registers }));
    expect(await rowOf("Caja 1")).toHaveTextContent(TEXTS.usable);
    expect(await rowOf("Caja 1")).not.toHaveTextContent(TEXTS.notUsable);
    expect(await rowOf("Caja 2")).toHaveTextContent(TEXTS.notUsable);
    // `is_usable` does not look at the credentials, the account nor the provider.
    expect(`${TEXTS.usable} ${TEXTS.notUsable}`).not.toMatch(/cobro/);
  });

  it("test_RN_INT_14_a_deactivated_link_shows_no_registers", async () => {
    const links = [branchLink({ is_active: false, allowed_actions: ["branch_link.reactivate"] })];
    await open(branchBackend({ links, registers: [cashRegister()], allowed: REGISTER_CREATORS }));
    await cardOf(MANAGED.name);
    await screen.findByRole("button", { name: LINK_TEXTS.reactivate });
    expect(screen.queryByRole("region", { name: TEXTS.title })).toBeNull();
    expect(screen.queryByText("Caja 1")).toBeNull();
    expect(screen.queryByRole("button", { name: TEXTS.create })).toBeNull();
  });

  it("test_RN_INT_25_operator_and_viewer_only_read", async () => {
    const links = [branchLink({ allowed_actions: [] })];
    const registers = [cashRegister({ allowed_actions: [] })];
    await open(branchBackend({ links, registers, allowed: READ_ACTIONS }));
    expect(await rowOf("Caja 1")).toBeVisible();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("test_Q_447_without_cash_register_create_there_is_no_button", async () => {
    // Who can link but not create a register: the action decides, not the role.
    await open(branchBackend({ links: [branchLink()] }));
    expect(await screen.findByText(TEXTS.empty)).toBeVisible();
    expect(await screen.findByRole("button", { name: LINK_TEXTS.create })).toBeVisible();
    expect(screen.queryByRole("button", { name: TEXTS.create })).toBeNull();
  });

  it("test_RF_INT_09_empty_offers_to_create", async () => {
    await open(branchBackend({ links: [branchLink()], allowed: REGISTER_CREATORS }));
    expect(await screen.findByText(TEXTS.empty)).toBeVisible();
    expect(await screen.findByRole("button", { name: TEXTS.create })).toBeEnabled();
  });

  it.each([
    ["branch", { branch: { ...CENTRO, is_active: false } }, TEXTS.branchInactive],
    [
      "integration",
      { integrations: [{ ...MANAGED, status: "inactive" as const }] },
      TEXTS.integrationInactive,
    ],
    ["provider", { integrations: [{ ...MANAGED, provider_available: false }] }, TEXTS.providerGone],
  ])("test_Q_431_with_the_%s_not_available_it_says_why", async (_case, answers, reason) => {
    await open(branchBackend({ links: [branchLink()], allowed: REGISTER_CREATORS, ...answers }));
    const button = await screen.findByRole("button", { name: TEXTS.create });
    expect(button).toBeDisabled();
    expect(button).toHaveAccessibleDescription(reason);
  });

  it("test_Q_442_without_a_store_it_cannot_be_created_and_says_why", async () => {
    // The link by hand of a provider that does not manage points of sale needs no store.
    const links = [branchLink({ store_ref: "", store_origin: "none" }), PLAIN_LINK];
    await open(branchBackend({ links, allowed: REGISTER_CREATORS }));
    const managed = within(await section(await cardOf(MANAGED.name)));
    const button = await managed.findByRole("button", { name: TEXTS.create });
    expect(button).toBeDisabled();
    expect(button).toHaveAccessibleDescription(TEXTS.noStore);
    const plain = within(await section(await cardOf(PLAIN.name)));
    expect(plain.getByRole("button", { name: TEXTS.create })).toBeEnabled();
  });

  it("test_RN_INT_25_the_actions_are_the_registers_own", async () => {
    const registers = [cashRegister({ allowed_actions: ["cash_register.update"] }), INACTIVE];
    await open(branchBackend({ links: [branchLink()], registers }));
    const first = within(await rowOf("Caja 1"));
    expect(first.getByRole("button", { name: TEXTS.edit })).toHaveAccessibleDescription(/Caja 1/);
    expect(first.queryByRole("button", { name: TEXTS.deactivate })).toBeNull();
    const second = within(await rowOf("Caja vieja"));
    expect(second.getByRole("button", { name: TEXTS.reactivate })).toBeVisible();
    expect(second.queryByRole("button", { name: TEXTS.deactivate })).toBeNull();
  });

  it("test_RF_INT_09_skeleton_while_they_load", async () => {
    const registers = () => new Promise<Response>(() => undefined);
    await open(branchBackend({ links: [branchLink()], registers }));
    expect(await screen.findByRole("status", { name: TEXTS.loading })).toBeVisible();
    expect(screen.queryByText(TEXTS.empty)).toBeNull();
  });

  it("test_RF_INT_09_an_error_retries", async () => {
    const registers = () => problem(500, "internal_error", "Falló");
    await open(branchBackend({ links: [branchLink()], registers }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Falló");
    expect(screen.queryByText(TEXTS.empty)).toBeNull();
    network.respond = branchBackend({ links: [branchLink()], registers: [cashRegister()] });
    await userEvent.click(within(alert).getByRole("button", { name: "Reintentar" }));
    expect(await rowOf("Caja 1")).toBeVisible();
  });

  it("test_RN_INT_25_without_permission_it_is_said", async () => {
    const registers = () => problem(403, "forbidden", "raw-title");
    await open(branchBackend({ links: [branchLink()], registers, allowed: REGISTER_CREATORS }));
    expect(await screen.findByText(TEXTS.forbidden)).toBeVisible();
    expect(screen.queryByRole("button", { name: TEXTS.create })).toBeNull();
    expect(document.body).not.toHaveTextContent("raw-title");
  });

  it.each([
    ["deactivate", cashRegister(), TEXTS.deactivateTitle, TEXTS.deactivated],
    ["reactivate", INACTIVE, TEXTS.reactivateTitle, TEXTS.reactivated],
  ] as const)(
    "test_RF_INT_09_%s_asks_first_and_says_it_was_done",
    async (action, register, title, done) => {
      const route = `${REGISTERS}${register.id}/${action}/`;
      const answer = () => json({ ...register, is_active: !register.is_active });
      const routes = { [`POST ${route}`]: answer };
      await open(branchBackend({ links: [branchLink()], registers: [register], routes }));
      const row = within(await rowOf(register.name));
      await userEvent.click(row.getByRole("button", { name: TEXTS[action] }));
      const dialog = await screen.findByRole("dialog", { name: title });
      expect(dialog).toHaveTextContent(register.name);
      expect(sent("POST", route)).toHaveLength(0);
      const before = sent("GET", REGISTERS).length;
      await userEvent.click(within(dialog).getByRole("button", { name: CONFIRM.confirm }));

      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
      expect(screen.getByText(done)).toBeVisible();
      await waitFor(() => expect(screen.getByText(done).closest("[role=alert]")).toHaveFocus());
      expect(await sent("POST", route)[0]!.text()).toBe("");
      await waitFor(() => expect(sent("GET", REGISTERS).length).toBeGreaterThan(before));
    },
  );

  it("test_RF_INT_09_reactivating_with_a_taken_name_says_to_rename", async () => {
    const errors = [{ field: "name", code: "taken", message: "raw-message" }];
    const route = `POST ${REGISTERS}${INACTIVE.id}/reactivate/`;
    const routes = { [route]: () => problem(400, "validation_error", "raw-title", { errors }) };
    await open(branchBackend({ links: [branchLink()], registers: [INACTIVE], routes }));
    await userEvent.click(await screen.findByRole("button", { name: TEXTS.reactivate }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: CONFIRM.confirm }));

    expect(await within(dialog).findByText(ERRORS.nameTakenReactivating)).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: CONFIRM.confirm })).toBeNull();
    expect(dialog).not.toHaveTextContent(/raw-/);
  });

  it("test_RF_INT_09_an_unknown_outcome_is_a_warning_and_a_409_after_it_is_not_repeated", async () => {
    const register = cashRegister();
    let calls = 0;
    const answer = () =>
      ++calls === 1
        ? problem(504, "bff.upstream_timeout", "raw-title")
        : problem(409, "invalid_transition", "raw-title");
    const routes = { [`POST ${REGISTERS}${register.id}/deactivate/`]: answer };
    await open(branchBackend({ links: [branchLink()], registers: [register], routes }));
    const row = within(await rowOf("Caja 1"));
    await userEvent.click(row.getByRole("button", { name: TEXTS.deactivate }));
    const dialog = await screen.findByRole("dialog");
    const confirm = () => within(dialog).getByRole("button", { name: CONFIRM.confirm });
    await userEvent.click(confirm());
    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(ERRORS.uncertain.lifecycle);
    expect(alert).toHaveClass("MuiAlert-colorWarning");
    await userEvent.click(confirm());
    expect(await within(dialog).findByText(ERRORS.maybeDone.lifecycle)).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: CONFIRM.confirm })).toBeNull();
  });
});
