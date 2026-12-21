import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ORGANIZATION_HEADER } from "@/lib/api-client";
import { json, problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { ACTION_ERROR_TEXTS as ERRORS } from "../lib/integration-action-errors";
import { CONFIRM_TEXTS as CONFIRM } from "./ConfirmActionDialog";
import { pathOf } from "./create-integration.test-helpers";
import {
  DEACTIVATE,
  DETAIL,
  detail,
  detailBackend,
  DISCONNECT,
  ID,
  REACTIVATE,
} from "./integration-detail.test-helpers";
import { LIFECYCLE_TEXTS as TEXTS } from "./IntegrationLifecycleDialogs";
import { IntegrationDetailScreen } from "./IntegrationDetailScreen";
import { management } from "./integrations.test-helpers";

// "Desactivar", "Reactivar" (an inactive one) and "Desconectar" (RF-INT-06, RN-INT-14, RN-INT-18,
// RN-INT-24, design.md §3.9, §4.5, §6.1) inside the real detail, through the real api-client
// against a fake BFF.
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

const ACTIVE = detail({
  allowed_actions: ["integration.update", "integration.deactivate", "integration.disconnect"],
});
const INACTIVE = detail({
  status: "inactive",
  allowed_actions: ["integration.update", "integration.reactivate", "integration.disconnect"],
});
const sent = (path: string) =>
  network.requests.filter((request) => request.method === "POST" && pathOf(request) === path);

async function open(respond: Respond) {
  network.respond = respond;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <IntegrationDetailScreen integrationId={ID} />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { level: 1, name: "Mostrador" });
}

async function ask(button: string, title: string) {
  await userEvent.click(screen.getByRole("button", { name: button }));
  return screen.findByRole("dialog", { name: title });
}

const confirmIn = (dialog: HTMLElement) =>
  within(dialog).getByRole("button", { name: CONFIRM.confirm });

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  network.requests.length = 0;
});

describe("IntegrationLifecycleDialogs (RF-INT-06, design.md §3.9, §6.1)", () => {
  it("test_RF_INT_06_deactivate_asks_first_and_says_it_was_done", async () => {
    const deactivated = () => json(detail({ status: "inactive" }));
    await open(detailBackend({ shown: ACTIVE, routes: { [`POST ${DEACTIVATE}`]: deactivated } }));
    const dialog = await ask(TEXTS.deactivate, TEXTS.deactivateTitle);
    expect(dialog).toHaveTextContent(TEXTS.deactivateBody);
    await userEvent.click(confirmIn(dialog));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText(TEXTS.deactivated)).toBeVisible();
    const [post] = sent(DEACTIVATE);
    expect(post!.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
    expect(await post!.text()).toBe("");
    await waitFor(() =>
      expect(network.requests.filter((request) => pathOf(request) === DETAIL)).toHaveLength(2),
    );
  });

  it("test_RF_INT_06_cancel_sends_nothing", async () => {
    await open(detailBackend({ shown: ACTIVE }));
    const dialog = await ask(TEXTS.deactivate, TEXTS.deactivateTitle);
    await userEvent.click(within(dialog).getByRole("button", { name: CONFIRM.cancel }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(network.requests.filter(({ method }) => method === "POST")).toHaveLength(0);
  });

  it("test_RF_INT_06_an_inactive_one_is_reactivated_without_credentials", async () => {
    const reactivated = () => json(detail({ status: "active" }));
    await open(detailBackend({ shown: INACTIVE, routes: { [`POST ${REACTIVATE}`]: reactivated } }));
    expect(screen.queryByRole("button", { name: TEXTS.deactivate })).toBeNull();
    const dialog = await ask(TEXTS.reactivate, TEXTS.reactivateTitle);
    // Its credentials may be invalid or its account unconfirmed (RN-INT-26): no promise.
    expect(dialog).toHaveTextContent(TEXTS.reactivateBody);
    expect(dialog).not.toHaveTextContent(/vuelve a admitir cobros/i);
    await userEvent.click(confirmIn(dialog));

    expect(await screen.findByText(TEXTS.reactivated)).toBeVisible();
    expect(await sent(REACTIVATE)[0]!.text()).toBe("");
  });

  it("test_RN_INT_24_disconnect_warns_it_deletes_the_credentials", async () => {
    const disconnected = () => json(detail({ status: "disconnected" }));
    await open(detailBackend({ shown: ACTIVE, routes: { [`POST ${DISCONNECT}`]: disconnected } }));
    const dialog = await ask(TEXTS.disconnect, TEXTS.disconnectTitle);
    expect(dialog).toHaveTextContent(TEXTS.disconnectBody);
    await userEvent.click(confirmIn(dialog));

    expect(await screen.findByText(TEXTS.disconnected)).toBeVisible();
    expect(sent(DISCONNECT)).toHaveLength(1);
  });

  it("test_RN_INT_24_with_pending_charges_disconnect_is_disabled_with_the_reason", async () => {
    const blocked = detail({
      ...ACTIVE,
      management: management({ disconnect_blocked_reason: "pending_charges" }),
    });
    await open(detailBackend({ shown: blocked }));
    const button = screen.getByRole("button", { name: TEXTS.disconnect });

    expect(button).toBeDisabled();
    expect(button).toHaveAccessibleDescription(TEXTS.pendingCharges);
    expect(screen.getByText(TEXTS.pendingCharges)).toBeVisible();
  });

  it("test_RN_INT_24_pending_charges_found_on_disconnecting_changes_nothing", async () => {
    const refused = () => problem(409, "pending_charges", "raw-title");
    await open(detailBackend({ shown: ACTIVE, routes: { [`POST ${DISCONNECT}`]: refused } }));
    const dialog = await ask(TEXTS.disconnect, TEXTS.disconnectTitle);
    await userEvent.click(confirmIn(dialog));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(ERRORS.pending_charges);
    expect(dialog).not.toHaveTextContent(/raw-/);
  });

  it("test_RF_INT_06_actions_follow_the_integrations_allowed_actions", async () => {
    await open(detailBackend({ shown: detail({ allowed_actions: [] }) }));
    for (const name of [TEXTS.deactivate, TEXTS.reactivate, TEXTS.disconnect]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
  });

  it("test_RF_INT_06_one_request_and_it_cannot_be_closed_meanwhile", async () => {
    let answer: (response: Response) => void = () => undefined;
    const pending = () => new Promise<Response>((resolve) => (answer = resolve));
    await open(detailBackend({ shown: ACTIVE, routes: { [`POST ${DEACTIVATE}`]: pending } }));
    const dialog = await ask(TEXTS.deactivate, TEXTS.deactivateTitle);
    const confirm = confirmIn(dialog);
    fireEvent.click(confirm);
    fireEvent.click(confirm);

    await waitFor(() => expect(confirm).toBeDisabled());
    expect(within(dialog).getByRole("button", { name: CONFIRM.cancel })).toBeDisabled();
    // Escape from inside the modal, where the focus is.
    expect(dialog.contains(document.activeElement)).toBe(true);
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.getByRole("dialog")).toBeVisible();
    act(() => answer(json(detail({ status: "inactive" }))));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(sent(DEACTIVATE)).toHaveLength(1);
  });

  it.each([
    ["forbidden", () => problem(403, "forbidden", "raw-title"), ERRORS.forbidden],
    [
      "suspended",
      () => problem(409, "organization_suspended", "raw-title"),
      ERRORS.organization_suspended,
    ],
    ["gone", () => problem(404, "not_found", "raw-title"), ERRORS.not_found],
    ["moved", () => problem(409, "invalid_transition", "raw-title"), ERRORS.invalid_transition],
    [
      "busy",
      () => problem(503, "organization_busy", "Organización ocupada"),
      "Organización ocupada",
    ],
    ["no answer", () => Promise.reject(new TypeError("raw-network")), ERRORS.uncertain.lifecycle],
    [
      "5xx",
      () => problem(502, "bff.upstream_unavailable", "raw-title"),
      ERRORS.uncertain.lifecycle,
    ],
    ["2xx off contract", () => json({}), ERRORS.uncertain.lifecycle],
  ])("test_RF_INT_06_a_refusal_%s_stays_in_the_dialog", async (_case, refuse, text) => {
    await open(detailBackend({ shown: ACTIVE, routes: { [`POST ${DEACTIVATE}`]: refuse } }));
    const dialog = await ask(TEXTS.deactivate, TEXTS.deactivateTitle);
    await userEvent.click(confirmIn(dialog));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(text);
    expect(dialog).not.toHaveTextContent(/raw-/);
    expect(screen.queryByText(TEXTS.deactivated)).toBeNull();
  });

  it("test_RF_INT_06_after_an_uncertain_answer_a_409_does_not_invite_to_repeat", async () => {
    let calls = 0;
    const answers: Respond = () =>
      ++calls === 1
        ? problem(504, "bff.upstream_timeout", "raw-title")
        : problem(409, "invalid_transition", "raw-title");
    await open(detailBackend({ shown: ACTIVE, routes: { [`POST ${DEACTIVATE}`]: answers } }));
    const dialog = await ask(TEXTS.deactivate, TEXTS.deactivateTitle);
    await userEvent.click(confirmIn(dialog));
    await within(dialog).findByText(ERRORS.uncertain.lifecycle);
    await userEvent.click(confirmIn(dialog));

    expect(await within(dialog).findByText(ERRORS.maybeDone.lifecycle)).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: CONFIRM.confirm })).toBeNull();
  });
});
