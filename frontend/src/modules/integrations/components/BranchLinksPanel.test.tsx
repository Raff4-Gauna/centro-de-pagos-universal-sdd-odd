import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

import { LINK_ERROR_TEXTS as ERRORS } from "../lib/branch-link-errors";
import {
  branchBackend,
  branchLink,
  CREATORS,
  LINKS,
  MANAGED,
  PLAIN,
} from "./branch-detail.test-helpers";
import { BRANCH_LINKS_TEXTS as TEXTS } from "./BranchLinksPanel";
import { CONFIRM_TEXTS as CONFIRM } from "./ConfirmActionDialog";
import { CATALOG, pathOf } from "./create-integration.test-helpers";

// The links of a branch with the integrations (RF-INT-10, RN-INT-23, RN-INT-25, design.md §3.9,
// §6.1, §6.5) inside the real detail of the branch, against a fake BFF.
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

const cardOf = (name: string) => screen.findByRole("listitem", { name });
const DEACTIVATED = branchLink({
  integration_id: PLAIN.id,
  store_ref: "",
  store_origin: "none",
  data: {},
  is_active: false,
  deactivated_at: "2026-12-11T12:00:00Z",
  allowed_actions: ["branch_link.reactivate"],
});

describe("BranchLinksPanel (RF-INT-10, RN-INT-25, design.md §3.9)", () => {
  it("test_RF_INT_10_lists_every_link_active_or_not_with_its_data", async () => {
    await open(branchBackend({ links: [branchLink(), DEACTIVATED] }));

    const active = await cardOf(MANAGED.name);
    expect(within(active).getByText(TEXTS.active)).toBeVisible();
    expect(active).toHaveTextContent("store-77");
    expect(active).toHaveTextContent(TEXTS.origins.created);
    await waitFor(() => expect(active).toHaveTextContent("Zona del vínculoPlanta baja"));
    const inactive = await cardOf(PLAIN.name);
    expect(within(inactive).getByText(TEXTS.inactive)).toBeVisible();
    expect(inactive).toHaveTextContent(TEXTS.origins.none);
    const [request] = sent("GET", LINKS);
    expect(new URL(request!.url).searchParams.get("branch_id")).toBe(CENTRO.id);
  });

  it("test_RN_INT_25_operator_and_viewer_only_read", async () => {
    const links = [branchLink({ allowed_actions: [] })];
    await open(branchBackend({ links, allowed: READ_ACTIONS }));

    const card = await cardOf(MANAGED.name);
    // Their role does not read the catalog: the field is named as the backend names it.
    await waitFor(() => expect(card).toHaveTextContent("areaPlanta baja"));
    expect(screen.queryByRole("button")).toBeNull();
    expect(sent("GET", CATALOG)).toHaveLength(0);
  });

  it("test_Q_447_without_branch_link_create_there_is_no_button", async () => {
    // Suspended: the read of the catalog stays, creating does not.
    const allowed = CREATORS.filter((action) => action !== "branch_link.create");
    await open(branchBackend({ allowed }));
    expect(await screen.findByText(TEXTS.empty)).toBeVisible();
    expect(screen.queryByRole("button", { name: TEXTS.create })).toBeNull();
  });

  it("test_RF_INT_10_empty_offers_to_link", async () => {
    await open(branchBackend());
    expect(await screen.findByText(TEXTS.empty)).toBeVisible();
    expect(screen.getAllByRole("button", { name: TEXTS.create })).toHaveLength(1);
  });

  it("test_Q_431_an_inactive_branch_cannot_be_linked_and_says_why", async () => {
    await open(branchBackend({ branch: { ...CENTRO, is_active: false } }));
    const button = await screen.findByRole("button", { name: TEXTS.create });
    expect(button).toBeDisabled();
    expect(button).toHaveAccessibleDescription(TEXTS.branchInactive);
  });

  it.each([
    ["links", { links: () => problem(500, "internal_error", "Falló") }],
    [
      "integrations",
      { links: [branchLink()], integrations: () => problem(500, "internal_error", "Falló") },
    ],
  ])("test_RF_INT_10_an_error_of_the_%s_retries", async (_case, answers) => {
    await open(branchBackend(answers));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Falló");
    expect(screen.queryByText(TEXTS.empty)).toBeNull();
    network.respond = branchBackend({ links: [branchLink()] });
    await userEvent.click(within(alert).getByRole("button", { name: "Reintentar" }));
    expect(await cardOf(MANAGED.name)).toBeVisible();
  });

  it("test_RN_INT_25_a_role_that_cannot_read_links_is_told", async () => {
    await open(branchBackend({ links: () => problem(403, "forbidden", "raw-title") }));
    expect(await screen.findByText(TEXTS.forbidden)).toBeVisible();
    expect(document.body).not.toHaveTextContent("raw-title");
  });

  it("test_RF_INT_10_skeleton_while_the_links_load", async () => {
    await open(branchBackend({ links: () => new Promise<Response>(() => undefined) }));
    expect(await screen.findByRole("status", { name: TEXTS.loading })).toBeVisible();
  });

  it.each([
    ["deactivate", branchLink(), TEXTS.deactivateTitle, TEXTS.deactivated],
    ["reactivate", DEACTIVATED, TEXTS.reactivateTitle, TEXTS.reactivated],
  ] as const)(
    "test_RN_INT_23_%s_asks_first_and_says_it_was_done",
    async (action, link, title, done) => {
      const route = `${LINKS}${link.id}/${action}/`;
      const answer = () => json({ ...link, is_active: !link.is_active });
      await open(branchBackend({ links: [link], routes: { [`POST ${route}`]: answer } }));
      const ask = async () => {
        await userEvent.click(await screen.findByRole("button", { name: TEXTS[action] }));
        return screen.findByRole("dialog", { name: title });
      };
      await userEvent.click(within(await ask()).getByRole("button", { name: CONFIRM.cancel }));
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
      expect(sent("POST", route)).toHaveLength(0);

      const before = sent("GET", LINKS).length;
      await userEvent.click(within(await ask()).getByRole("button", { name: CONFIRM.confirm }));
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
      expect(screen.getByText(done)).toBeVisible();
      await waitFor(() => expect(screen.getByText(done).closest("[role=alert]")).toHaveFocus());
      expect(await sent("POST", route)[0]!.text()).toBe("");
      await waitFor(() => expect(sent("GET", LINKS).length).toBeGreaterThan(before));
    },
  );

  it("test_RN_INT_26_reactivating_a_link_does_not_promise_that_it_will_be_used", () => {
    // Its integration or the branch may be inactive.
    expect(TEXTS.reactivateBody).not.toMatch(/vuelve a usar|cobros/);
  });

  it("test_RN_INT_25_the_actions_are_the_links_own", async () => {
    await open(branchBackend({ links: [branchLink({ allowed_actions: [] })] }));
    await cardOf(MANAGED.name);
    expect(await screen.findByRole("button", { name: TEXTS.create })).toBeVisible();
    expect(screen.queryByRole("button", { name: TEXTS.deactivate })).toBeNull();
    expect(screen.queryByRole("button", { name: TEXTS.reactivate })).toBeNull();
  });

  it("test_RF_INT_10_one_request_and_it_cannot_be_closed_meanwhile", async () => {
    const link = branchLink();
    const route = `${LINKS}${link.id}/deactivate/`;
    let answer: (response: Response) => void = () => undefined;
    const pending = () => new Promise<Response>((resolve) => (answer = resolve));
    await open(branchBackend({ links: [link], routes: { [`POST ${route}`]: pending } }));
    await userEvent.click(await screen.findByRole("button", { name: TEXTS.deactivate }));
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: CONFIRM.confirm });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    await waitFor(() => expect(confirm).toBeDisabled());

    expect(within(dialog).getByRole("button", { name: CONFIRM.cancel })).toBeDisabled();
    fireEvent.keyDown(within(dialog).getByRole("heading"), { key: "Escape" });
    // A closing dialog stays mounted while it fades: what tells is whether it ends up gone.
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(screen.getByRole("dialog")).toBeVisible();
    act(() => answer(json({ ...link, is_active: false })));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(sent("POST", route)).toHaveLength(1);
  });

  it("test_RF_INT_10_a_409_after_an_uncertain_answer_does_not_invite_to_repeat", async () => {
    const link = branchLink();
    let calls = 0;
    const answers: Respond = () =>
      ++calls === 1
        ? problem(504, "bff.upstream_timeout", "raw-title")
        : problem(409, "invalid_transition", "raw-title");
    const route = `POST ${LINKS}${link.id}/deactivate/`;
    await open(branchBackend({ links: [link], routes: { [route]: answers } }));
    await userEvent.click(await screen.findByRole("button", { name: TEXTS.deactivate }));
    const dialog = await screen.findByRole("dialog");
    const confirm = () => within(dialog).getByRole("button", { name: CONFIRM.confirm });
    await userEvent.click(confirm());
    expect(await within(dialog).findByText(ERRORS.uncertain.lifecycle)).toBeVisible();
    expect(screen.queryByText(TEXTS.deactivated)).toBeNull();
    await userEvent.click(confirm());

    expect(await within(dialog).findByText(ERRORS.maybeDone.lifecycle)).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: CONFIRM.confirm })).toBeNull();
    expect(dialog).not.toHaveTextContent("raw-title");
  });

  it("test_RN_INT_26_says_when_the_integration_of_the_link_is_not_active", async () => {
    const integrations = [{ ...MANAGED, status: "disconnected" as const }, PLAIN];
    const links = [branchLink(), { ...DEACTIVATED, is_active: true }];
    await open(branchBackend({ links, integrations }));
    expect(await cardOf(MANAGED.name)).toHaveTextContent(TEXTS.integrationInactive);
    expect(await cardOf(PLAIN.name)).not.toHaveTextContent(TEXTS.integrationInactive);
  });
});
