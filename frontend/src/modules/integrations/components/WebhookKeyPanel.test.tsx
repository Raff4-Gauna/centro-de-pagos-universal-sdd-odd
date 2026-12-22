import { onlineManager, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ORGANIZATION_HEADER } from "@/lib/api-client";
import { json, problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { integrationQueryKey } from "../hooks/useIntegration";
import { pathOf } from "./create-integration.test-helpers";
import { DETAIL, detail, detailBackend, ID, REGENERATE } from "./integration-detail.test-helpers";
import { IntegrationDetailScreen } from "./IntegrationDetailScreen";
import { management } from "./integrations.test-helpers";
import { WEBHOOK_KEY_TEXTS as TEXTS } from "./WebhookKeyPanel";

// The webhook routing key in the detail (RF-INT-14, RN-INT-27, AC-INT-41, design.md §3.9, §6.1):
// shown to owner and admin, copied, and regenerated after a confirmation, through the real
// api-client against a fake BFF.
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

const OLD_KEY = "fake-route-key";
const NEW_KEY = "fake-new-route-key";
const MANAGING = detail({
  allowed_actions: ["integration.update", "integration.regenerate_webhook_key"],
});
const posts = () => network.requests.filter(({ method }) => method === "POST");
const CONSOLE = ["log", "info", "warn", "error", "debug"] as const;

async function open(respond: Respond) {
  network.respond = respond;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <IntegrationDetailScreen integrationId={ID} />
    </QueryClientProvider>,
  );
  return { client, panel: await screen.findByRole("region", { name: TEXTS.title }) };
}

// The backend after a regeneration: the detail brings the new key.
function regenerated(regenerate?: Respond): Respond {
  const after = detail({
    ...MANAGING,
    management: management({ webhook_route_key: NEW_KEY }),
  });
  return detailBackend({ shown: after, regenerate });
}
function regenerating(answer: Respond = () => json({ webhook_route_key: NEW_KEY })) {
  const regenerate: Respond = (request) => {
    network.respond = regenerated(regenerate);
    return answer(request);
  };
  return detailBackend({ shown: MANAGING, regenerate });
}

async function confirmRegenerate(panel: HTMLElement) {
  await userEvent.click(within(panel).getByRole("button", { name: TEXTS.regenerate }));
  const dialog = await screen.findByRole("dialog", { name: TEXTS.confirmTitle });
  await userEvent.click(within(dialog).getByRole("button", { name: TEXTS.confirm }));
  return dialog;
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  onlineManager.setOnline(true);
  network.requests.length = 0;
  window.localStorage.clear();
  window.sessionStorage.clear();
});

describe("WebhookKeyPanel (RF-INT-14, RN-INT-27, design.md §3.9)", () => {
  it("test_RF_INT_14_shows_the_key_and_copies_it", async () => {
    const user = userEvent.setup();
    const { panel } = await open(detailBackend({ shown: MANAGING }));
    const write = vi.spyOn(navigator.clipboard, "writeText");

    expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveValue(OLD_KEY);
    expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveAttribute("readonly");
    await user.click(within(panel).getByRole("button", { name: TEXTS.copy }));

    expect(write).toHaveBeenCalledWith(OLD_KEY);
    expect(await within(panel).findByRole("status")).toHaveTextContent(TEXTS.copied);
    // The clipboard and nowhere else in the browser (RN-INT-27).
    expect(window.localStorage).toHaveLength(0);
    expect(window.sessionStorage).toHaveLength(0);
  });

  it("test_RN_INT_27_copied_is_not_said_of_a_key_that_changed", async () => {
    const user = userEvent.setup();
    // It was regenerated, but the answer got lost: the detail read again brings the new key.
    const lost = () => Promise.reject(new TypeError("raw-network"));
    const { client, panel } = await open(regenerating(lost));
    await user.click(within(panel).getByRole("button", { name: TEXTS.copy }));
    expect(await within(panel).findByText(TEXTS.copied)).toBeVisible();

    // Asking to regenerate already leaves it out.
    await user.click(within(panel).getByRole("button", { name: TEXTS.regenerate }));
    const dialog = await screen.findByRole("dialog", { name: TEXTS.confirmTitle });
    expect(within(panel).queryByText(TEXTS.copied)).toBeNull();
    await user.click(within(dialog).getByRole("button", { name: TEXTS.cancel }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    await user.click(within(panel).getByRole("button", { name: TEXTS.copy }));
    expect(await within(panel).findByText(TEXTS.copied)).toBeVisible();
    // Somebody else regenerates it: the field changes under the notice.
    await act(() =>
      client.setQueryData(integrationQueryKey(ACME.id, ID), {
        ...MANAGING,
        management: management({ webhook_route_key: NEW_KEY }),
      }),
    );
    await waitFor(() =>
      expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveValue(NEW_KEY),
    );
    expect(within(panel).queryByText(TEXTS.copied)).toBeNull();
  });

  it("test_RN_INT_27_after_an_unknown_outcome_nothing_vouches_for_the_shown_key", async () => {
    const user = userEvent.setup();
    const lost = () => Promise.reject(new TypeError("raw-network"));
    const { panel } = await open(regenerating(lost));
    await user.click(within(panel).getByRole("button", { name: TEXTS.copy }));
    const dialog = await confirmRegenerate(panel);
    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(TEXTS.errors.uncertain);
    expect(alert).toHaveClass("MuiAlert-colorWarning");
    expect(TEXTS.errors.uncertain).toMatch(/puede estar viejo/);
    await user.click(within(dialog).getByRole("button", { name: TEXTS.cancel }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveValue(NEW_KEY);
    expect(within(panel).queryByText(TEXTS.copied)).toBeNull();
    // The detail was read again: the key on screen is the current one.
    expect(within(panel).queryByText(TEXTS.doubtful)).toBeNull();
  });

  it("test_RN_INT_27_the_doubt_stays_until_the_detail_is_read_again", async () => {
    const user = userEvent.setup();
    const lost = () => {
      const shown = () => problem(503, "service_unavailable", "Servicio no disponible");
      network.respond = detailBackend({ shown });
      return Promise.reject(new TypeError("raw-network"));
    };
    const { panel } = await open(detailBackend({ shown: MANAGING, regenerate: lost }));
    expect(within(panel).queryByText(TEXTS.doubtful)).toBeNull();
    const dialog = await confirmRegenerate(panel);
    await within(dialog).findByRole("alert");
    await user.click(within(dialog).getByRole("button", { name: TEXTS.cancel }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    const retry = await screen.findByRole("button", { name: "Reintentar" });
    expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveValue(OLD_KEY);
    const doubt = within(panel).getByText(TEXTS.doubtful).closest("[role=alert]");
    expect(doubt).toHaveClass("MuiAlert-colorWarning");

    network.respond = regenerated();
    await user.click(retry);
    await waitFor(() =>
      expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveValue(NEW_KEY),
    );
    expect(within(panel).queryByText(TEXTS.doubtful)).toBeNull();
  });

  it.each([
    ["forbidden", () => problem(403, "forbidden", "raw-title")],
    ["suspended", () => problem(409, "organization_suspended", "raw-title")],
    ["busy", () => problem(503, "organization_busy", "Organización ocupada")],
  ])("test_RN_INT_27_a_refusal_%s_casts_no_doubt_on_the_key", async (_case, refuse) => {
    // A known refusal says the key did not change: only an unknown outcome warns about it, even
    // when the detail cannot be read again afterwards.
    const user = userEvent.setup();
    const refusing = () => {
      const shown = () => problem(503, "service_unavailable", "Servicio no disponible");
      network.respond = detailBackend({ shown });
      return refuse();
    };
    const { panel } = await open(detailBackend({ shown: MANAGING, regenerate: refusing }));
    const dialog = await confirmRegenerate(panel);
    expect(await within(dialog).findByRole("alert")).toHaveClass("MuiAlert-colorError");
    await user.click(within(dialog).getByRole("button", { name: TEXTS.cancel }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    await screen.findByRole("button", { name: "Reintentar" });
    expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveValue(OLD_KEY);
    expect(within(panel).queryByText(TEXTS.doubtful)).toBeNull();
  });

  it("test_Q_448_the_texts_speak_of_the_identifier_and_where_it_goes", () => {
    // Only the identifier is shown: no text may promise a URL to copy from here.
    for (const text of [TEXTS.confirmBody, TEXTS.regenerated]) {
      expect(text).not.toMatch(/URL nueva/);
      expect(text).toMatch(/identificador/i);
      expect(text).toMatch(/URL de notificaciones/);
    }
  });

  it("test_AC_INT_41_without_network_it_fails_at_once_and_is_not_sent_later", async () => {
    const lost = () => Promise.reject(new TypeError("raw-network"));
    const { panel } = await open(detailBackend({ shown: MANAGING, regenerate: lost }));
    onlineManager.setOnline(false);
    const dialog = await confirmRegenerate(panel);
    expect(await within(dialog).findByText(TEXTS.errors.uncertain)).toBeVisible();
    onlineManager.setOnline(true);
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
    expect(posts()).toHaveLength(1);
  });

  it("test_RF_INT_14_a_refused_copy_says_to_copy_it_by_hand", async () => {
    const user = userEvent.setup();
    const { panel } = await open(detailBackend({ shown: MANAGING }));
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("denied"));
    await user.click(within(panel).getByRole("button", { name: TEXTS.copy }));

    expect(await within(panel).findByText(TEXTS.copyFailed)).toBeVisible();
  });

  it("test_AC_INT_41_regenerate_asks_first_and_warns_to_paste_the_new_url", async () => {
    const { panel } = await open(regenerating());
    await userEvent.click(within(panel).getByRole("button", { name: TEXTS.regenerate }));

    const dialog = await screen.findByRole("dialog", { name: TEXTS.confirmTitle });
    expect(dialog).toHaveTextContent(TEXTS.confirmBody);
    await userEvent.click(within(dialog).getByRole("button", { name: TEXTS.cancel }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts()).toHaveLength(0);
    expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveValue(OLD_KEY);
  });

  it("test_AC_INT_41_regenerate_shows_the_new_key_and_says_to_paste_it", async () => {
    const { panel } = await open(regenerating());
    await confirmRegenerate(panel);

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(within(panel).getByRole("alert")).toHaveTextContent(TEXTS.regenerated);
    expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveValue(NEW_KEY);
    expect(document.body.innerHTML).not.toContain(OLD_KEY);
    const [post] = posts();
    expect(pathOf(post!)).toBe(REGENERATE);
    expect(post!.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
    expect(await post!.text()).toBe("");
    await waitFor(() =>
      expect(network.requests.filter((request) => pathOf(request) === DETAIL)).toHaveLength(2),
    );
  });

  it("test_AC_INT_41_the_new_key_shows_before_the_detail_is_read_again", async () => {
    const stalled: Respond = (request) =>
      pathOf(request) === DETAIL
        ? new Promise<Response>(() => undefined)
        : detailBackend({ shown: MANAGING })(request);
    const { panel } = await open(
      detailBackend({
        shown: MANAGING,
        regenerate: () => {
          network.respond = stalled;
          return json({ webhook_route_key: NEW_KEY });
        },
      }),
    );
    await confirmRegenerate(panel);

    await waitFor(() =>
      expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveValue(NEW_KEY),
    );
  });

  it("test_AC_INT_41_a_2xx_without_the_key_is_not_regenerated", async () => {
    const { panel } = await open(detailBackend({ shown: MANAGING, regenerate: () => json({}) }));
    const dialog = await confirmRegenerate(panel);

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(TEXTS.errors.uncertain);
    expect(within(panel).queryByText(TEXTS.regenerated)).toBeNull();
  });

  it("test_AC_INT_41_the_key_goes_to_no_log_url_storage_nor_mutation", async () => {
    const spies = CONSOLE.map((level) => vi.spyOn(console, level));
    const { client, panel } = await open(regenerating());
    await confirmRegenerate(panel);
    await waitFor(() =>
      expect(within(panel).getByRole("textbox", { name: TEXTS.field })).toHaveValue(NEW_KEY),
    );

    await waitFor(() => expect(client.getMutationCache().getAll()).toHaveLength(0));
    const logged = spies.flatMap((spy) => spy.mock.calls).join();
    for (const key of [OLD_KEY, NEW_KEY]) {
      expect(logged).not.toContain(key);
      expect(window.location.href).not.toContain(key);
      for (const request of network.requests) expect(request.url).not.toContain(key);
    }
    expect(window.localStorage).toHaveLength(0);
    expect(window.sessionStorage).toHaveLength(0);
  });

  it("test_AC_INT_41_without_the_action_it_is_only_copied", async () => {
    // A suspended company or a role without the action: the backend does not bring it.
    const { panel } = await open(detailBackend({ shown: detail({ allowed_actions: [] }) }));
    expect(within(panel).getByRole("button", { name: TEXTS.copy })).toBeVisible();
    expect(within(panel).queryByRole("button", { name: TEXTS.regenerate })).toBeNull();
  });

  it.each([
    ["forbidden", () => problem(403, "forbidden", "raw-title"), TEXTS.errors.forbidden],
    [
      "suspended",
      () => problem(409, "organization_suspended", "raw-title"),
      TEXTS.errors.organization_suspended,
    ],
    ["gone", () => problem(404, "not_found", "raw-title"), TEXTS.errors.not_found],
    [
      "busy",
      () => problem(503, "organization_busy", "Organización ocupada"),
      "Organización ocupada",
    ],
    ["no answer", () => Promise.reject(new TypeError("raw-network")), TEXTS.errors.uncertain],
    ["5xx", () => problem(502, "bff.upstream_unavailable", "raw-title"), TEXTS.errors.uncertain],
  ])("test_AC_INT_41_a_refusal_%s_stays_in_the_dialog", async (_case, refuse, text) => {
    const { panel } = await open(detailBackend({ shown: MANAGING, regenerate: refuse }));
    const dialog = await confirmRegenerate(panel);

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(text);
    const unknown = text === TEXTS.errors.uncertain;
    expect(alert).toHaveClass(unknown ? "MuiAlert-colorWarning" : "MuiAlert-colorError");
    expect(dialog).not.toHaveTextContent(/raw-/);
    expect(within(panel).queryByText(TEXTS.regenerated)).toBeNull();
  });

  it("test_AC_INT_41_regenerates_once_and_cannot_be_closed_meanwhile", async () => {
    let answer: (response: Response) => void = () => undefined;
    const pending = () => new Promise<Response>((resolve) => (answer = resolve));
    const { panel } = await open(regenerating(pending));
    await userEvent.click(within(panel).getByRole("button", { name: TEXTS.regenerate }));
    const dialog = await screen.findByRole("dialog", { name: TEXTS.confirmTitle });
    const confirm = within(dialog).getByRole("button", { name: TEXTS.confirm });
    fireEvent.click(confirm);
    fireEvent.click(confirm);

    await waitFor(() => expect(confirm).toBeDisabled());
    expect(within(dialog).getByRole("button", { name: TEXTS.cancel })).toBeDisabled();
    await userEvent.keyboard("{Escape}");
    expect(screen.getByRole("dialog")).toBeVisible();
    act(() => answer(json({ webhook_route_key: NEW_KEY })));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts()).toHaveLength(1);
  });
});
