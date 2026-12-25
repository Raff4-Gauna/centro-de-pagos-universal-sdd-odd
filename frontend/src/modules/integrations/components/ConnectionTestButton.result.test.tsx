import {
  defaultScheduler,
  notifyManager,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { orgQueryKey } from "@/lib/api-client";
import { problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import type { Integration } from "../hooks/useIntegrations";
import { connectionReasonText } from "../lib/connection-messages";
import { CONNECTION_STATUS_LABELS } from "../lib/integration-labels";
import { CONNECTION_TEST_TEXTS as TEXTS } from "./ConnectionTestButton";
import { detail, detailBackend, ID, testAnswer } from "./integration-detail.test-helpers";
import { DETAIL_TEXTS, IntegrationDetailScreen } from "./IntegrationDetailScreen";

// When the result of "Probar conexión" goes away (design.md §3.9, 1.0.14), inside the real detail:
// when the detail is read again after another action, or when the wait of a `429` ends; never for
// what the test itself writes. The rest of the button: ConnectionTestButton.test.tsx.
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
  render(
    <QueryClientProvider client={client}>
      <IntegrationDetailScreen integrationId={ID} />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { level: 1, name: "Mostrador" });
  return client;
}

const button = () => screen.getByRole("button", { name: TEXTS.test });
async function run() {
  await userEvent.click(button());
  return screen.findByRole("alert");
}

// Another action finished (in this tab or in another one): the detail is read again as it left it.
async function readAgain(client: QueryClient, after: Integration) {
  network.respond = detailBackend({ shown: after });
  await act(() => client.invalidateQueries({ queryKey: orgQueryKey(ACME.id, "integrations") }));
}

const gone = () => waitFor(() => expect(screen.queryByRole("alert")).toBeNull());

const SHOWN = detail().management!;
const LATER = "2026-12-04T12:00:00Z";

// What only another action changes, one at a time.
const OTHER_ACTIONS: readonly (readonly [string, Partial<Integration>])[] = [
  ["the_status", { status: "inactive" }],
  ["the_name", { name: "Depósito" }],
  ["the_configuration", { management: { ...SHOWN, configuration: { legend: "Depósito" } } }],
  [
    "the_credentials",
    { management: { ...SHOWN, credentials: { ...SHOWN.credentials!, updated_at: LATER } } },
  ],
  ["the_webhook_key", { management: { ...SHOWN, webhook_route_key: "fake-other-route-key" } }],
  ["the_deactivation_date", { management: { ...SHOWN, deactivated_at: LATER } }],
  ["the_disconnection_date", { management: { ...SHOWN, disconnected_at: LATER } }],
];

function throttled(retryAfter: string | null): Respond {
  return () => {
    const response = problem(429, "throttled", "Demasiadas solicitudes");
    if (retryAfter !== null) {
      response.headers.set("retry-after", retryAfter);
    }
    return response;
  };
}

// On fake timers the query client tells its observers in a microtask instead of with a timer, so
// the clock moves only when a test moves it: the result shows at the instant of the press.
// `fireEvent` leaves the focus in the body, so the result takes it when it arrives.
async function runOnFakeTimers() {
  vi.useFakeTimers();
  notifyManager.setScheduler((notify) => queueMicrotask(notify));
  fireEvent.click(button());
  for (let step = 0; step < 50 && screen.queryByRole("alert") === null; step += 1) {
    await act(() => vi.advanceTimersByTimeAsync(0));
  }
  return screen.getByRole("alert");
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  notifyManager.setScheduler(defaultScheduler);
  vi.useRealTimers();
});

describe("ConnectionTestButton, when its result goes away (RF-INT-05, design.md §3.9)", () => {
  it.each(OTHER_ACTIONS)(
    "test_RF_INT_05_another_action_that_changes_%s_clears_the_result",
    async (_change, changes) => {
      const client = await open(detailBackend({}));
      await run();

      await readAgain(client, detail(changes));
      await gone();
      expect(button()).toBeEnabled();
    },
  );

  it("test_RF_INT_05_what_the_test_itself_writes_keeps_its_result", async () => {
    const written = {
      connection_status: "connection_error",
      connection_reason: "timeout",
      connection_checked_at: LATER,
      account_id: "account-2",
    } as const;
    const test = () => {
      const { connection_status, ...rest } = written;
      network.respond = detailBackend({
        shown: detail({ connection_status, management: { ...SHOWN, ...rest } }),
      });
      return testAnswer(written);
    };
    await open(detailBackend({ test }));
    const alert = await run();
    expect(alert).toHaveTextContent(connectionReasonText("timeout"));

    // The test's own reading again lands after its result shows (useTestConnection's `onSettled`).
    expect(await screen.findByText(CONNECTION_STATUS_LABELS.connection_error)).toBeVisible();
    expect(screen.getByText("account-2")).toBeVisible();
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
    expect(screen.getByRole("alert")).toBe(alert);
  });

  it("test_RF_INT_05_another_action_during_the_test_does_not_cut_it_short", async () => {
    let answer: (response: Response) => void = () => undefined;
    const test = () => new Promise<Response>((resolve) => (answer = resolve));
    const client = await open(detailBackend({ test }));
    fireEvent.click(button());
    await screen.findByText(TEXTS.testing);

    await readAgain(client, detail({ name: "Depósito" }));
    await screen.findByRole("heading", { level: 1, name: "Depósito" });
    answer(testAnswer());

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(TEXTS.connected);
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
    expect(screen.getByRole("alert")).toBe(alert);
  });

  it("test_RF_INT_05_a_cleared_result_gives_its_focus_to_the_button", async () => {
    const client = await open(detailBackend({}));
    const alert = await run();
    act(() => alert.focus());

    await readAgain(client, detail({ name: "Depósito" }));
    await gone();
    expect(button()).toHaveFocus();
  });

  it("test_RF_INT_05_clearing_the_result_leaves_the_focus_where_the_person_went", async () => {
    const client = await open(detailBackend({}));
    await run();
    const back = screen.getByRole("link", { name: DETAIL_TEXTS.back });
    act(() => back.focus());

    await readAgain(client, detail({ name: "Depósito" }));
    await gone();
    expect(back).toHaveFocus();
  });

  it("test_RNF_INT_08_the_429_notice_goes_when_its_wait_ends", async () => {
    await open(detailBackend({ test: throttled("3") }));
    const notice = await runOnFakeTimers();
    expect(notice).toHaveTextContent("Esperá 3 segundos");
    expect(notice).toHaveFocus();

    await act(() => vi.advanceTimersByTimeAsync(2_999));
    expect(screen.getByRole("alert")).toBe(notice);
    await act(() => vi.advanceTimersByTimeAsync(1));
    expect(screen.queryByRole("alert")).toBeNull();
    // The notice had the focus: the button takes it.
    expect(button()).toHaveFocus();
  });

  it("test_RNF_INT_08_a_new_test_during_the_wait_keeps_its_result", async () => {
    let calls = 0;
    const test = (request: Request) => (calls++ === 0 ? throttled("3")(request) : testAnswer());
    await open(detailBackend({ test }));
    await runOnFakeTimers();
    await act(() => vi.advanceTimersByTimeAsync(2_999));

    fireEvent.click(button());
    await act(() => vi.advanceTimersByTimeAsync(1));
    expect(screen.getByRole("alert")).toHaveTextContent(TEXTS.connected);
  });

  it.each([
    ["without_retry_after", null, "Esperá unos segundos"],
    // 999999999 s is longer than a timer takes: scheduled, it would go at once.
    ["with_a_wait_longer_than_a_timer_takes", "999999999", "Esperá 999999999 segundos"],
  ] as const)("test_RNF_INT_08_429_%s_keeps_the_notice", async (_case, retryAfter, text) => {
    await open(detailBackend({ test: throttled(retryAfter) }));
    const notice = await runOnFakeTimers();
    expect(notice).toHaveTextContent(text);

    await act(() => vi.advanceTimersByTimeAsync(60_000));
    expect(screen.getByRole("alert")).toBe(notice);
  });
});
