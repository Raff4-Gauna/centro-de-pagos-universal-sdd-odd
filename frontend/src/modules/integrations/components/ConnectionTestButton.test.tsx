import { onlineManager, QueryClient, QueryClientProvider } from "@tanstack/react-query";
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

import { useIntegrations } from "../hooks/useIntegrations";
import { connectionReasonText } from "../lib/connection-messages";
import { CONNECTION_TEST_TEXTS as TEXTS } from "./ConnectionTestButton";
import { CURRENT, LIST, pathOf, READERS } from "./create-integration.test-helpers";
import {
  DETAIL,
  detail,
  detailBackend,
  ID,
  TEST,
  testAnswer,
} from "./integration-detail.test-helpers";
import { DETAIL_TEXTS, IntegrationDetailScreen } from "./IntegrationDetailScreen";
import { SECTION_TEXTS } from "./IntegrationDetailSections";

// "Probar conexión" (RF-INT-05, RN-INT-10, design.md §4.4) inside the real detail, with a list of
// the company mounted beside it, as Inicio and the list screen are.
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

const requests = (method: string, path: string) =>
  network.requests.filter((request) => request.method === method && pathOf(request) === path);

function ListReader() {
  return <p>{`lista ${useIntegrations(ACME.id).data?.length ?? "-"}`}</p>;
}

async function open(respond: Respond) {
  network.respond = respond;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const tree = () => (
    <QueryClientProvider client={client}>
      <ListReader />
      <IntegrationDetailScreen integrationId={ID} />
    </QueryClientProvider>
  );
  const { rerender } = render(tree());
  await screen.findByRole("heading", { level: 1, name: "Mostrador" });
  await screen.findByText("lista 1");
  return { again: () => rerender(tree()) };
}

const button = () => screen.getByRole("button", { name: TEXTS.test });
async function run() {
  await userEvent.click(button());
  return screen.findByRole("alert");
}

// "error" only for what did fail: an unknown result is a "warning" (RN-INT-21).
const SEVERITIES = {
  success: "MuiAlert-colorSuccess",
  warning: "MuiAlert-colorWarning",
  error: "MuiAlert-colorError",
} as const;

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  onlineManager.setOnline(true);
  network.requests.length = 0;
});

describe("ConnectionTestButton (RF-INT-05, RN-INT-10, design.md §4.4)", () => {
  it("test_RF_INT_05_tests_and_reads_again_the_detail_the_list_and_the_company", async () => {
    await open(detailBackend({}));
    const alert = await run();

    expect(alert).toHaveTextContent(TEXTS.connected);
    expect(alert).toHaveClass(SEVERITIES.success);
    expect(requests("POST", TEST)).toHaveLength(1);
    expect(requests("POST", TEST)[0]!.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
    expect(await requests("POST", TEST)[0]!.text()).toBe("");
    for (const path of [DETAIL, LIST, CURRENT]) {
      await waitFor(() => expect(requests("GET", path)).toHaveLength(2));
    }
  });

  it.each([
    ["connection_error", "timeout", "warning"],
    ["connection_error", "invalid_provider_response", "warning"],
    ["credentials_invalid", "auth_invalid", "error"],
  ] as const)("test_RN_INT_10_%s_%s_says_what_to_do_as_%s", async (status, reason, severity) => {
    const test = () => testAnswer({ connection_status: status, connection_reason: reason });
    await open(detailBackend({ test }));
    const alert = await run();

    expect(alert).toHaveTextContent(connectionReasonText(reason));
    expect(alert).not.toHaveTextContent(TEXTS.connected);
    expect(alert).toHaveClass(SEVERITIES[severity]);
    expect(document.body.innerHTML).not.toContain(reason);
  });

  it("test_RN_INT_21_a_status_without_a_result_is_not_connected", async () => {
    await open(detailBackend({ test: () => testAnswer({ connection_status: "unverified" }) }));
    const alert = await run();
    expect(alert).toHaveTextContent(TEXTS.unverified);
    expect(alert).toHaveClass(SEVERITIES.warning);
  });

  it.each([
    ["a_2xx_without_the_status", () => json({ account_id: "account-987" })],
    ["a_5xx", () => problem(504, "bff.upstream_timeout", "raw-title")],
    ["no_answer", () => Promise.reject(new TypeError("raw-network"))],
  ])("test_RF_INT_05_%s_is_an_unknown_result_not_a_failure", async (_case, test) => {
    await open(detailBackend({ test }));
    const alert = await run();
    expect(alert).toHaveTextContent(/No pudimos saber/);
    expect(alert).toHaveClass(SEVERITIES.warning);
    expect(alert).not.toHaveTextContent(/raw-/);
  });

  it("test_RN_INT_09_the_result_does_not_follow_to_another_company", async () => {
    // Both companies are in the cache: no loading state takes the result away on the way.
    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(BETA.id));
    const { again } = await open(detailBackend({}));
    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
    again();
    await screen.findByRole("heading", { level: 1, name: "Mostrador" });
    expect(await run()).toHaveTextContent(TEXTS.connected);

    vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(BETA.id));
    again();
    expect(screen.getByRole("heading", { level: 1, name: "Mostrador" })).toBeVisible();
    expect(screen.queryByText(TEXTS.connected)).toBeNull();
  });

  it("test_RN_INT_19_409_shows_its_text_and_the_state_that_was_saved", async () => {
    const test = () => {
      network.respond = detailBackend({
        shown: detail({
          connection_status: "connection_error",
          management: { ...detail().management!, connection_reason: "account_mismatch" },
        }),
      });
      return problem(409, "account_mismatch", "x", { detail: "raw-detail" });
    };
    await open(detailBackend({ test }));
    const alert = await run();

    expect(alert).toHaveTextContent(connectionReasonText("account_mismatch"));
    expect(alert).toHaveClass(SEVERITIES.error);
    expect(await screen.findByText("Error de conexión")).toBeVisible();
    // The reading again that brought the saved state is over: the result is still there.
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
    expect(screen.getByRole("alert")).toHaveTextContent(connectionReasonText("account_mismatch"));
    expect(document.body.innerHTML).not.toContain("raw-detail");
  });

  it("test_RNF_INT_08_429_says_how_long_to_wait", async () => {
    const test = () => {
      const response = problem(429, "throttled", "Demasiadas solicitudes");
      response.headers.set("retry-after", "37");
      return response;
    };
    await open(detailBackend({ test }));
    expect(await run()).toHaveTextContent("Esperá 37 segundos");
    expect(button()).toBeEnabled();
  });

  it("test_RN_INT_15_suspended_meanwhile_keeps_the_message_without_the_button", async () => {
    const test = () => {
      network.respond = detailBackend({
        allowed: READERS,
        shown: detail({ allowed_actions: [] }),
      });
      return problem(409, "organization_suspended", "x");
    };
    await open(detailBackend({ test }));
    await run();
    await waitFor(() => expect(screen.queryByRole("button", { name: TEXTS.test })).toBeNull());
    expect(screen.getByRole("alert")).toHaveTextContent(/suspendida/);
  });

  it("test_RN_INT_09_gone_meanwhile_shows_that_it_does_not_exist", async () => {
    const gone = () => problem(404, "not_found", "x");
    const test = () => {
      network.respond = detailBackend({ shown: gone });
      return gone();
    };
    await open(detailBackend({ test }));
    await userEvent.click(button());
    expect(await screen.findByRole("region", { name: DETAIL_TEXTS.missing })).toBeVisible();
    expect(screen.queryByText("Mostrador")).toBeNull();
  });

  it("test_RF_INT_05_sends_once_and_says_it_is_testing", async () => {
    let answer: (response: Response) => void = () => undefined;
    const test = () => new Promise<Response>((resolve) => (answer = resolve));
    await open(detailBackend({ test }));
    const press = button();
    fireEvent.click(press);
    fireEvent.click(press);
    expect(await screen.findByText(TEXTS.testing)).toBeVisible();
    expect(press).toBeDisabled();
    expect(screen.queryByRole("alert")).toBeNull();
    // A browser takes the focus away from a button that gets disabled.
    act(() => press.blur());
    answer(testAnswer());

    const alert = await screen.findByRole("alert");
    await waitFor(() => expect(alert).toHaveFocus());
    expect(requests("POST", TEST)).toHaveLength(1);
    expect(screen.queryByText(TEXTS.testing)).toBeNull();
  });

  it("test_RF_INT_05_the_focus_is_not_taken_from_where_the_person_went", async () => {
    let answer: (response: Response) => void = () => undefined;
    const test = () => new Promise<Response>((resolve) => (answer = resolve));
    await open(detailBackend({ test }));
    fireEvent.click(button());
    await screen.findByText(TEXTS.testing);
    const back = screen.getByRole("link", { name: DETAIL_TEXTS.back });
    act(() => back.focus());
    answer(testAnswer());

    await screen.findByRole("alert");
    expect(back).toHaveFocus();
  });

  it("test_RF_INT_05_without_network_it_fails_at_once_and_is_not_sent_later", async () => {
    await open(detailBackend({ test: () => Promise.reject(new TypeError("raw-network")) }));
    onlineManager.setOnline(false);
    expect(await run()).toHaveTextContent(/No pudimos saber/);
    onlineManager.setOnline(true);
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
    expect(requests("POST", TEST)).toHaveLength(1);
  });

  it("test_RF_INT_03_if_the_detail_cannot_be_read_again_it_says_so", async () => {
    const test = () => {
      network.respond = detailBackend({
        shown: () => problem(503, "service_unavailable", "Servicio no disponible"),
      });
      return testAnswer();
    };
    await open(detailBackend({ test }));
    await userEvent.click(button());
    expect(await screen.findByText(TEXTS.connected)).toBeVisible();
    const stale = (await screen.findByText("Servicio no disponible")).closest<HTMLElement>(
      "[role=alert]",
    )!;
    expect(within(stale).getByRole("button", { name: "Reintentar" })).toBeVisible();
    expect(screen.getByText(SECTION_TEXTS.account)).toBeVisible();
  });
});
