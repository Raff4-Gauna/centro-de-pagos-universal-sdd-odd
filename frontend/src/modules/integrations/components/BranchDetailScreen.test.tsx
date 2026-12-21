import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import BranchDetailPage from "@/app/(dashboard)/configuracion/sucursales/[id]/page";
import { ORGANIZATION_HEADER } from "@/lib/api-client";
import { CENTRO, problem } from "@/modules/tenancy/components/branches.test-helpers";
import {
  ACME,
  activeOrganizationResult,
  BETA,
} from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import {
  BRANCH,
  branchBackend,
  branchLink,
  LINKS,
  MANAGED,
  openLinkDialog,
} from "./branch-detail.test-helpers";
import { BRANCH_DETAIL_TEXTS as TEXTS, BranchDetailScreen } from "./BranchDetailScreen";
import { BRANCH_LINKS_TEXTS as PANEL } from "./BranchLinksPanel";
import { CURRENT, pathOf } from "./create-integration.test-helpers";

// The detail of a branch (RF-INT-10, spec §14 "Sucursales y cajas", design.md §3.9) from its real
// page, through the real api-client against a fake BFF.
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

describe("BranchDetailScreen (RF-INT-10, spec §14, design.md §3.9)", () => {
  it("test_RF_INT_10_shows_the_branch_and_the_way_back", async () => {
    await open(branchBackend());

    expect(await screen.findByRole("heading", { level: 1, name: "Centro" })).toBeVisible();
    expect(screen.getByText("C-01")).toBeVisible();
    expect(screen.getByText("Av. Siempreviva 742")).toBeVisible();
    expect(screen.getByRole("link", { name: TEXTS.back })).toHaveAttribute(
      "href",
      "/configuracion/sucursales",
    );
    expect(sent("GET", BRANCH)[0]!.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
  });

  it("test_RF_INT_10_skeleton_while_it_loads", async () => {
    await open(branchBackend({ branch: () => new Promise<Response>(() => undefined) }));
    expect(screen.getByRole("status", { name: "Cargando" })).toHaveAttribute("aria-busy", "true");
  });

  it("test_RF_INT_10_an_error_retries", async () => {
    const failing = () => problem(503, "service_unavailable", "Sin servicio");
    await open(branchBackend({ branch: failing }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Sin servicio");
    network.respond = branchBackend();
    await userEvent.click(within(alert).getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Centro" })).toBeVisible();
  });

  it.each([
    [403, "forbidden", TEXTS.forbidden],
    [404, "not_found", TEXTS.missing],
  ])("test_RN_INT_25_a_%s_says_so_and_asks_for_no_link", async (status, code, text) => {
    await open(branchBackend({ branch: () => problem(status, code, "raw-title") }));
    expect(await screen.findByRole("region", { name: text })).toBeVisible();
    expect(document.body).not.toHaveTextContent("raw-title");
    expect(sent("GET", LINKS)).toHaveLength(0);
  });

  it.each(["..", "sample"])(
    "test_RN_INT_09_an_address_without_an_id_%s_is_not_asked",
    async (id) => {
      await open(branchBackend(), id);
      expect(screen.getByRole("region", { name: TEXTS.missing })).toBeVisible();
      expect(network.requests).toHaveLength(0);
    },
  );

  it("test_Q_447_unknown_actions_are_said_and_no_button_is_shown", async () => {
    const failing = () => problem(500, "internal_error", "raw-title");
    await open(branchBackend({ routes: { [`GET ${CURRENT}`]: failing } }));
    expect(await screen.findByText(TEXTS.actionsUnknown)).toBeVisible();
    expect(screen.queryByRole("button", { name: PANEL.create })).toBeNull();
    network.respond = branchBackend();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("button", { name: PANEL.create })).toBeVisible();
  });

  it("test_RN_INT_13_changing_company_leaves_nothing_of_the_previous_one", async () => {
    network.respond = branchBackend({ links: [branchLink()] });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const tree = () => (
      <QueryClientProvider client={client}>
        <BranchDetailScreen branchId={CENTRO.id} />
      </QueryClientProvider>
    );
    const { rerender } = render(tree());
    await userEvent.click(await screen.findByRole("button", { name: PANEL.deactivate }));
    expect(await screen.findByRole("dialog")).toBeVisible();

    network.requests.length = 0;
    // The same id answers in the other company too: only a kept state could show the dialog.
    network.respond = branchBackend();
    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(BETA.id));
    rerender(tree());

    expect(document.body).not.toHaveTextContent(CENTRO.name);
    expect(await screen.findByText(PANEL.empty)).toBeVisible();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.body).not.toHaveTextContent(MANAGED.name);
    for (const request of network.requests) {
      expect(request.headers.get(ORGANIZATION_HEADER)).toBe(BETA.id);
    }
  });

  it("test_RN_INT_13_a_company_already_read_does_not_keep_the_open_dialog_either", async () => {
    network.respond = branchBackend();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const tree = () => (
      <QueryClientProvider client={client}>
        <BranchDetailScreen branchId={CENTRO.id} />
      </QueryClientProvider>
    );
    const { rerender } = render(tree());
    await openLinkDialog();
    const goTo = (id: string) => {
      vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(id));
      rerender(tree());
    };
    goTo(BETA.id);
    await openLinkDialog();
    // Everything of ACME is still in the cache: no loading state closes the dialog on the way.
    goTo(ACME.id);
    expect(screen.getByRole("button", { name: PANEL.create })).toBeVisible();
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
