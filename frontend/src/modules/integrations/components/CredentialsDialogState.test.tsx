import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { UseFormReturn } from "react-hook-form";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { ACTION_ERROR_TEXTS as ERRORS } from "../lib/integration-action-errors";
import { pathOf, SECRET } from "./create-integration.test-helpers";
import { CREDENTIALS_TEXTS as TEXTS } from "./CredentialsDialog";
import {
  CREDENTIALS,
  detail,
  detailBackend,
  ID,
  REACTIVATE,
  savedAnswer,
} from "./integration-detail.test-helpers";
import { IntegrationDetailScreen } from "./IntegrationDetailScreen";
import { management } from "./integrations.test-helpers";

// What the dialog of the credentials keeps while the integration changes behind it, and what it
// leaves when it goes away (RF-INT-04, RF-INT-06, RN-INT-04, design.md §3.9), inside the real
// detail. The rest of the dialog: CredentialsDialog.test.tsx.
type Respond = (request: Request) => Response | Promise<Response>;
const network = vi.hoisted(() => ({
  respond: (() => new Response(null, { status: 500 })) as Respond,
  requests: [] as Request[],
}));

const forms = vi.hoisted(() => [] as UseFormReturn[]);

// The real form, kept to read its values while the dialog is open.
vi.mock("react-hook-form", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-hook-form")>();
  return {
    ...actual,
    useForm: (options: never) => {
      const form = actual.useForm(options);
      forms.push(form as unknown as UseFormReturn);
      return form;
    },
  };
});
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

const REPLACING = detail({
  allowed_actions: ["integration.update", "integration.replace_credentials"],
});
const DISCONNECTED = detail({
  status: "disconnected",
  connection_status: "unverified",
  allowed_actions: ["integration.update", "integration.reactivate"],
  management: management({ credentials: null, disconnected_at: "2026-12-04T12:00:00Z" }),
});
const PUT = `PUT ${CREDENTIALS}`;
const sent = (method: string, path: string) =>
  network.requests.filter((request) => request.method === method && pathOf(request) === path);

async function open(respond: Respond) {
  network.respond = respond;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const { unmount } = render(
    <QueryClientProvider client={client}>
      <IntegrationDetailScreen integrationId={ID} />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { level: 1, name: "Mostrador" });
  return { unmount };
}

async function openDialog(button: string = TEXTS.replace, title: string = TEXTS.replaceTitle) {
  await userEvent.click(await screen.findByRole("button", { name: button }));
  return screen.findByRole("dialog", { name: title });
}

const secretIn = (dialog: HTMLElement) =>
  within(dialog).findByLabelText<HTMLInputElement>(/Token de acceso/);
const clientIn = (dialog: HTMLElement) =>
  within(dialog).getByLabelText<HTMLInputElement>(/Número de cliente/);

async function fill(dialog: HTMLElement, client = "cliente-2") {
  await userEvent.type(await secretIn(dialog), SECRET);
  await userEvent.type(clientIn(dialog), client);
}

async function save(dialog: HTMLElement, name: string = TEXTS.save) {
  await userEvent.click(within(dialog).getByRole("button", { name }));
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
});

afterEach(() => {
  network.requests.length = 0;
  forms.length = 0;
  window.localStorage.clear();
  window.sessionStorage.clear();
});

const lost = () => Promise.reject(new TypeError("raw-network"));
const changed = () => problem(409, "invalid_transition", "raw-title");

describe("CredentialsDialog while the integration changes (RF-INT-04, RF-INT-06)", () => {
  it("test_RF_INT_06_an_uncertain_reactivation_that_was_saved_is_not_turned_into_a_replace", async () => {
    const reactivate = () => {
      network.respond = detailBackend({
        shown: REPLACING,
        routes: { [`POST ${REACTIVATE}`]: changed },
      });
      return lost();
    };
    const routes = { [`POST ${REACTIVATE}`]: reactivate };
    await open(detailBackend({ shown: DISCONNECTED, routes }));
    const dialog = await openDialog(TEXTS.reactivate, TEXTS.reactivateTitle);
    await fill(dialog);
    await save(dialog, TEXTS.reactivateSave);
    await within(dialog).findByText(ERRORS.uncertain.reactivate);
    // It was saved: the screen behind already offers to replace them.
    await screen.findByRole("button", { name: TEXTS.replace, hidden: true });

    expect(dialog).toHaveAccessibleName(TEXTS.reactivateTitle);
    expect(dialog).toHaveTextContent(TEXTS.reactivateIntro);
    await save(dialog, TEXTS.reactivateSave);
    expect(await within(dialog).findByText(ERRORS.maybeDone.reactivate)).toBeVisible();
    expect(sent("POST", REACTIVATE)).toHaveLength(2);
    expect(sent("PUT", CREDENTIALS)).toHaveLength(0);
  });

  it("test_RF_INT_04_an_uncertain_replace_is_not_turned_into_a_reactivation", async () => {
    const replace = () => {
      // Meanwhile somebody disconnected it.
      network.respond = detailBackend({ shown: DISCONNECTED, routes: { [PUT]: changed } });
      return lost();
    };
    await open(detailBackend({ shown: REPLACING, routes: { [PUT]: replace } }));
    const dialog = await openDialog();
    await fill(dialog);
    await save(dialog);
    await within(dialog).findByText(ERRORS.uncertain.replace);
    await screen.findByRole("button", { name: TEXTS.reactivate, hidden: true });

    expect(dialog).toHaveAccessibleName(TEXTS.replaceTitle);
    expect(dialog).toHaveTextContent(TEXTS.replaceIntro);
    await save(dialog);
    expect(await within(dialog).findByText(ERRORS.maybeDone.replace)).toBeVisible();
    expect(sent("PUT", CREDENTIALS)).toHaveLength(2);
    expect(sent("POST", REACTIVATE)).toHaveLength(0);
  });

  it.each([
    // An uncertain reactivation that was saved: the integration behind is active again.
    ["reactivation", `POST ${REACTIVATE}`, DISCONNECTED, REPLACING, TEXTS.reactivated],
    // An uncertain replace while somebody disconnected it.
    ["replace", PUT, REPLACING, DISCONNECTED, TEXTS.replaced],
  ] as const)(
    "test_RF_INT_04_RF_INT_06_a_%s_saved_on_retry_speaks_of_the_mode_it_was_opened_with",
    async (_case, route, before, after, done) => {
      const succeed = () => savedAnswer("connected", null, { status: "active" });
      const first = () => {
        network.respond = detailBackend({ shown: after, routes: { [route]: succeed } });
        return lost();
      };
      await open(detailBackend({ shown: before, routes: { [route]: first } }));
      const reactivating = before === DISCONNECTED;
      const dialog = await openDialog(
        reactivating ? TEXTS.reactivate : TEXTS.replace,
        reactivating ? TEXTS.reactivateTitle : TEXTS.replaceTitle,
      );
      const button = reactivating ? TEXTS.reactivateSave : TEXTS.save;
      await fill(dialog);
      await save(dialog, button);
      await within(dialog).findByText(ERRORS.uncertain[reactivating ? "reactivate" : "replace"]);
      // The screen behind already shows the other status.
      const other = reactivating ? TEXTS.replace : TEXTS.reactivate;
      await screen.findByRole("button", { name: other, hidden: true });

      await save(dialog, button);
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
      expect(await screen.findByText(done)).toBeVisible();
      expect(screen.queryByText(reactivating ? TEXTS.replaced : TEXTS.reactivated)).toBeNull();
    },
  );

  it.each(["closing_it", "leaving_the_screen"])(
    "test_RN_INT_04_%s_empties_the_form_with_the_secret",
    async (how) => {
      const { unmount } = await open(detailBackend({ shown: REPLACING }));
      const dialog = await openDialog();
      await fill(dialog);
      const form = forms.at(-1)!;
      expect(JSON.stringify(form.getValues())).toContain(SECRET);
      if (how === "closing_it") {
        await save(dialog, TEXTS.cancel);
        await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
      } else {
        unmount();
      }
      expect(JSON.stringify(form.getValues())).not.toContain(SECRET);
    },
  );
});
