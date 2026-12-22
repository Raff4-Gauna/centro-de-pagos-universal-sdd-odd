import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import BranchDetailPage from "@/app/(dashboard)/configuracion/sucursales/[id]/page";
import { CENTRO, json, problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { REGISTER_ERROR_TEXTS as ERRORS } from "../lib/cash-register-errors";
import {
  branchBackend,
  branchLink,
  cashRegister,
  choose,
  MANAGED,
  pickMode,
  REGISTER_CREATORS,
  REGISTERS,
} from "./branch-detail.test-helpers";
import { CASH_REGISTER_DIALOG_TEXTS as TEXTS } from "./CashRegisterDialog";
import { CASH_REGISTERS_TEXTS as TABLE } from "./CashRegistersTable";

// What "Crear caja" keeps and says when things change while it is open (RF-INT-09),
// inside the real detail of the branch, against a fake BFF.
type Respond = (request: Request) => Response | Promise<Response>;
const network = vi.hoisted(() => ({
  respond: (() => new Response(null, { status: 500 })) as Respond,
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
      fetch: async (request: Request) => network.respond(request),
    }),
  };
});

async function open(respond: Respond) {
  network.respond = respond;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const page = await BranchDetailPage({ params: Promise.resolve({ id: CENTRO.id }) });
  render(<QueryClientProvider client={client}>{page}</QueryClientProvider>);
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

const LINK = branchLink();
const POS = `/api/branch-links/${LINK.id}/provider-pos/`;
const POST = `POST ${REGISTERS}`;
const created = () => json(cashRegister(), 201);
const mostrador = () => json([{ ref: "pos-1", name: "Mostrador" }]);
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

describe("CashRegisterDialog over a changing link (RF-INT-09, design.md §4.6)", () => {
  it("test_RN_INT_12_the_modes_stay_as_they_were_when_it_was_opened", async () => {
    const dialog = await readyToCreate(() => {
      // Read again, the integration manages no points of sale and is not active any more.
      const integrations = [{ ...MANAGED, status: "inactive" as const, capabilities: [] }];
      network.respond = branchBackend({ links: [LINK], allowed: REGISTER_CREATORS, integrations });
      return problem(503, "organization_busy", "Ocupada");
    });
    await submit(dialog);
    expect(await screen.findByText(TABLE.integrationInactive)).toBeInTheDocument();
    expect(within(dialog).getByRole("radio", { name: TEXTS.modes.create })).toBeChecked();
    expect(within(dialog).getByRole("radio", { name: TEXTS.modes.import })).toBeInTheDocument();
  });

  it.each([
    ["another_name", "Caja 2", ERRORS.conflict.create],
    ["the_same_name", " CAJA 1 ", ERRORS.maybeDone.create],
  ])("test_RF_INT_09_a_conflict_with_%s_after_an_unknown_outcome", async (_case, name, text) => {
    let calls = 0;
    const dialog = await readyToCreate(() =>
      ++calls === 1
        ? Promise.reject(new TypeError("raw-network"))
        : problem(409, "conflict", "raw-title"),
    );
    await submit(dialog);
    await within(dialog).findByText(ERRORS.uncertain.create);
    fireEvent.change(nameIn(dialog), { target: { value: name } });
    await submit(dialog);
    expect(await within(dialog).findByText(text)).toBeVisible();
  });

  it("test_RF_INT_09_every_unknown_outcome_is_remembered_not_only_the_last", async () => {
    let calls = 0;
    const dialog = await readyToCreate(() =>
      ++calls <= 2
        ? Promise.reject(new TypeError("raw-network"))
        : problem(409, "conflict", "raw-title"),
    );
    await submit(dialog);
    await within(dialog).findByText(ERRORS.uncertain.create);
    fireEvent.change(nameIn(dialog), { target: { value: "Caja 2" } });
    await submit(dialog);
    await within(dialog).findByText(ERRORS.uncertain.create);
    // Back to the first name: that first try may be the one that was saved.
    fireEvent.change(nameIn(dialog), { target: { value: "Caja 1" } });
    await submit(dialog);
    expect(await within(dialog).findByText(ERRORS.maybeDone.create)).toBeVisible();
    expect(calls).toBe(3);
  });

  it("test_RF_INT_09_the_same_pos_after_an_unknown_outcome_may_be_the_first_try", async () => {
    let calls = 0;
    const dialog = await readyToImport(mostrador, () =>
      ++calls === 1
        ? Promise.reject(new TypeError("raw-network"))
        : problem(409, "conflict", "raw-title"),
    );
    await press(dialog, TEXTS.search);
    await choose(dialog, TEXTS.pos, "Mostrador");
    await submit(dialog);
    await within(dialog).findByText(ERRORS.uncertain.create);
    fireEvent.change(nameIn(dialog), { target: { value: "Caja 2" } });
    await submit(dialog);
    expect(await within(dialog).findByText(ERRORS.maybeDone.create)).toBeVisible();
  });
});
