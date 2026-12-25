import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import type { Integration } from "../hooks/useIntegrations";
import { CONNECTION_TEST_TEXTS } from "./ConnectionTestButton";
import { SECRET } from "./create-integration.test-helpers";
import { CREDENTIALS_TEXTS as TEXTS } from "./CredentialsDialog";
import {
  CREDENTIALS,
  detail,
  detailBackend,
  ID,
  savedAnswer,
} from "./integration-detail.test-helpers";
import { IntegrationDetailScreen } from "./IntegrationDetailScreen";

// When the notice of saving the credentials goes (design.md §3.9, 1.0.14, H-32), inside the real
// detail: when the dialog opens again, as before, and when a test requested from the detail ends,
// whatever its result; never with the reading again after its own save. The focus it had when a
// test took it away goes to its button. The rest of the dialog: CredentialsDialog.test.tsx and
// CredentialsDialogState.test.tsx.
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

const testButton = () => screen.getByRole("button", { name: CONNECTION_TEST_TEXTS.test });

// Every reading again in flight is over and shown.
async function readingsDone(client: QueryClient) {
  await waitFor(() => expect(client.isFetching()).toBe(0));
  await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
}

// "Reemplazar credenciales" from the detail, with a full set.
async function replaceCredentials() {
  await userEvent.click(screen.getByRole("button", { name: TEXTS.replace }));
  const dialog = await screen.findByRole("dialog", { name: TEXTS.replaceTitle });
  const secret = await within(dialog).findByLabelText(/Token de acceso/);
  await userEvent.type(secret, SECRET, { delay: null });
  await userEvent.type(within(dialog).getByLabelText(/Número de cliente/), "cliente-2", {
    delay: null,
  });
  await userEvent.click(within(dialog).getByRole("button", { name: TEXTS.save }));
}

const ALLOWED = [
  "integration.update",
  "integration.test_connection",
  "integration.replace_credentials",
];
const SHOWN = detail({ allowed_actions: ALLOWED });
const REPLACED = detail({
  allowed_actions: ALLOWED,
  management: {
    ...SHOWN.management!,
    credentials: { ...SHOWN.management!.credentials!, updated_at: "2026-12-04T12:00:00Z" },
  },
});
const NOTICE = TEXTS.untested("provider_unavailable");

// The detail where saving the credentials tests them without reaching the provider; after it,
// the detail is read again as `after` says.
function savingUntested(after: Integration | Respond) {
  const save = () => {
    network.respond = detailBackend({ shown: after });
    return savedAnswer("connection_error", "provider_unavailable", REPLACED);
  };
  return detailBackend({ shown: SHOWN, routes: { [`PUT ${CREDENTIALS}`]: save } });
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

describe("CredentialsAction, when its notice goes away (RF-INT-04, design.md §3.9)", () => {
  // The first test since the detail opened, a later one, and a later one pressed while the earlier
  // result still shows: the reading again after saving failed, so nothing took that result away.
  it.each([
    ["", false, false],
    ["later_", true, false],
    ["repeated_", true, true],
  ] as const)(
    "test_RF_INT_04_a_%stest_from_the_detail_takes_the_notice_of_the_credentials_away",
    async (_which, testedBefore, readingFails) => {
      const failed = () => problem(500, "internal_error", "x");
      const client = await open(savingUntested(readingFails ? failed : REPLACED));
      if (testedBefore) {
        await userEvent.click(testButton());
        await screen.findByText(CONNECTION_TEST_TEXTS.connected);
        await readingsDone(client);
      }
      await replaceCredentials();
      expect(await screen.findByText(NOTICE)).toBeVisible();
      // The reading again after saving (with the new credentials, or failed) leaves it.
      await readingsDone(client);
      expect(screen.getByText(NOTICE)).toBeVisible();

      await userEvent.click(testButton());
      expect(await screen.findByText(CONNECTION_TEST_TEXTS.connected)).toBeVisible();
      await waitFor(() => expect(screen.queryByText(NOTICE)).toBeNull());
    },
  );

  // The notice takes the focus when it shows. "Probar conexión" pressed without moving the focus
  // (a screen reader in browse mode, a tap on iOS) leaves it there until the test takes it away.
  it("test_RF_INT_04_the_focus_of_a_notice_a_test_takes_away_goes_to_its_button", async () => {
    const client = await open(savingUntested(REPLACED));
    await replaceCredentials();
    const notice = (await screen.findByText(NOTICE)).closest('[role="alert"]');
    await readingsDone(client);
    expect(notice).toHaveFocus();

    fireEvent.click(testButton());
    expect(await screen.findByText(CONNECTION_TEST_TEXTS.connected)).toBeVisible();
    await waitFor(() => expect(screen.queryByText(NOTICE)).toBeNull());
    const replace = screen.getByRole("button", { name: TEXTS.replace });
    await waitFor(() => expect(replace).toHaveFocus());
  });

  // A click on "Probar conexión" moves the focus to it: the notice no longer has it.
  it("test_RF_INT_04_a_test_leaves_the_focus_the_notice_did_not_have", async () => {
    const client = await open(savingUntested(REPLACED));
    await replaceCredentials();
    expect(await screen.findByText(NOTICE)).toBeVisible();
    await readingsDone(client);

    await userEvent.click(testButton());
    const answer = await screen.findByText(CONNECTION_TEST_TEXTS.connected);
    await waitFor(() => expect(screen.queryByText(NOTICE)).toBeNull());
    await readingsDone(client);
    // On the button, or on the result if it took the focus from the disabled button.
    expect([testButton(), answer.closest('[role="alert"]')]).toContain(document.activeElement);
  });

  it("test_RF_INT_04_opening_the_dialog_again_takes_the_notice_away", async () => {
    const client = await open(savingUntested(REPLACED));
    await replaceCredentials();
    expect(await screen.findByText(NOTICE)).toBeVisible();
    await readingsDone(client);

    await userEvent.click(screen.getByRole("button", { name: TEXTS.replace }));
    expect(await screen.findByRole("dialog", { name: TEXTS.replaceTitle })).toBeVisible();
    expect(screen.queryByText(NOTICE)).toBeNull();
  });
});
