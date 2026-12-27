import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { UseFormReturn } from "react-hook-form";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ORGANIZATION_HEADER } from "@/lib/api-client";
import { json, problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import {
  FIELD_DATA_OUTDATED_TEXT,
  PROVIDER_NOT_REGISTERED_TEXT,
  refusedConnectionText,
  untestedConnectionText,
} from "../lib/connection-messages";
import { ACTION_ERROR_TEXTS as ERRORS } from "../lib/integration-action-errors";
import { SCHEMA_FIELD_ERRORS } from "../lib/schema-to-zod";
import { pathOf, SECRET } from "./create-integration.test-helpers";
import { CREDENTIALS_TEXTS as TEXTS } from "./CredentialsDialog";
import {
  CREDENTIALS,
  DETAIL,
  detail,
  detailBackend,
  ID,
  REACTIVATE,
  savedAnswer,
} from "./integration-detail.test-helpers";
import { IntegrationDetailScreen } from "./IntegrationDetailScreen";
import { management } from "./integrations.test-helpers";

// "Reemplazar credenciales" and reactivating a disconnected one with a new set (RF-INT-04,
// RF-INT-06, RN-INT-04, RN-INT-22, design.md §3.9 "Secretos en el navegador", §6.1) inside the
// real detail, through the real api-client against a fake BFF.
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
const CONSOLE = ["log", "info", "warn", "error", "debug"] as const;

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

async function openDialog(button: string = TEXTS.replace, title: string = TEXTS.replaceTitle) {
  await userEvent.click(await screen.findByRole("button", { name: button }));
  return screen.findByRole("dialog", { name: title });
}

const secretIn = (dialog: HTMLElement) =>
  within(dialog).findByLabelText<HTMLInputElement>(/Token de acceso/);
const clientIn = (dialog: HTMLElement) =>
  within(dialog).getByLabelText<HTMLInputElement>(/Número de cliente/);

async function fill(dialog: HTMLElement, client = "cliente-2") {
  await userEvent.type(await secretIn(dialog), SECRET, { delay: null });
  await userEvent.type(clientIn(dialog), client, { delay: null });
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

describe("CredentialsDialog (RF-INT-04, RN-INT-04, RN-INT-22, design.md §3.9)", () => {
  it("test_RF_INT_04_replace_starts_empty_and_says_the_test_went_well", async () => {
    await open(detailBackend({ shown: REPLACING, routes: { [PUT]: () => savedAnswer() } }));
    const dialog = await openDialog();

    // Nothing preloaded, not even the public field the detail shows.
    expect(await secretIn(dialog)).toHaveValue("");
    expect(await secretIn(dialog)).toHaveAttribute("type", "password");
    expect(await secretIn(dialog)).toHaveAttribute("autocomplete", "new-password");
    expect(clientIn(dialog)).toHaveValue("");
    await fill(dialog);
    await save(dialog);

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText(TEXTS.replaced)).toBeVisible();
    const [put] = sent("PUT", CREDENTIALS);
    expect(put!.headers.get(ORGANIZATION_HEADER)).toBe(ACME.id);
    expect(await put!.json()).toEqual({
      credentials: { api_token: SECRET, client_id: "cliente-2" },
    });
    await waitFor(() => expect(sent("GET", DETAIL)).toHaveLength(2));
  });

  it("test_RN_INT_22_saved_without_a_test_says_why_and_not_the_reason", async () => {
    const untested = () => savedAnswer("connection_error", "provider_unavailable");
    await open(detailBackend({ shown: REPLACING, routes: { [PUT]: untested } }));
    const dialog = await openDialog();
    await fill(dialog);
    await save(dialog);

    expect(await screen.findByText(TEXTS.untested("provider_unavailable"))).toBeVisible();
    expect(TEXTS.untested("provider_unavailable")).toContain(
      untestedConnectionText("provider_unavailable"),
    );
    expect(document.body.innerHTML).not.toContain("provider_unavailable");
  });

  it("test_RN_INT_04_the_secret_is_nowhere_once_it_is_saved", async () => {
    const spies = CONSOLE.map((level) => vi.spyOn(console, level));
    const client = await open(
      detailBackend({ shown: REPLACING, routes: { [PUT]: () => savedAnswer() } }),
    );
    const dialog = await openDialog();
    await fill(dialog);
    await save(dialog);
    await screen.findByText(TEXTS.replaced);

    await waitFor(() => expect(client.getMutationCache().getAll()).toHaveLength(0));
    const cached = JSON.stringify(
      client
        .getQueryCache()
        .getAll()
        .map(({ state }) => state.data),
    );
    expect(cached).not.toContain(SECRET);
    expect(document.body.innerHTML).not.toContain(SECRET);
    expect(spies.flatMap((spy) => spy.mock.calls).join()).not.toContain(SECRET);
    expect(window.location.href).not.toContain(SECRET);
    for (const request of network.requests) expect(request.url).not.toContain(SECRET);
    expect(window.localStorage).toHaveLength(0);
    expect(window.sessionStorage).toHaveLength(0);
    // Opened again, it is empty.
    const again = await openDialog();
    expect(await secretIn(again)).toHaveValue("");
  });

  it("test_RN_INT_04_the_secret_is_in_no_attribute_while_the_dialog_is_open", async () => {
    await open(detailBackend({ shown: REPLACING }));
    const dialog = await openDialog();
    await fill(dialog);

    expect(await secretIn(dialog)).toHaveValue(SECRET);
    expect(document.documentElement.outerHTML).not.toContain(SECRET);
    for (const element of document.querySelectorAll("*")) {
      for (const { value } of element.attributes) expect(value).not.toContain(SECRET);
    }
  });

  it("test_RN_INT_04_cancel_sends_nothing_and_drops_what_was_typed", async () => {
    await open(detailBackend({ shown: REPLACING }));
    const dialog = await openDialog();
    await fill(dialog);
    await userEvent.click(within(dialog).getByRole("button", { name: TEXTS.cancel }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    expect(sent("PUT", CREDENTIALS)).toHaveLength(0);
    const again = await openDialog();
    expect(await secretIn(again)).toHaveValue("");
    expect(clientIn(again)).toHaveValue("");
  });

  it("test_RF_INT_04_one_request_and_it_cannot_be_closed_meanwhile", async () => {
    let answer: (response: Response) => void = () => undefined;
    const pending = () => new Promise<Response>((resolve) => (answer = resolve));
    await open(detailBackend({ shown: REPLACING, routes: { [PUT]: pending } }));
    const dialog = await openDialog();
    await fill(dialog);
    const button = within(dialog).getByRole("button", { name: TEXTS.save });
    fireEvent.click(button);
    fireEvent.click(button);

    await waitFor(() =>
      expect(within(dialog).getByRole("button", { name: TEXTS.cancel })).toBeDisabled(),
    );
    await waitFor(() =>
      expect(within(dialog).getByRole("status")).toHaveTextContent(TEXTS.testing),
    );
    // Escape from inside the modal, where the focus is.
    expect(dialog.contains(document.activeElement)).toBe(true);
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.getByRole("dialog")).toBeVisible();
    act(() => answer(savedAnswer()));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(sent("PUT", CREDENTIALS)).toHaveLength(1);
  });

  it("test_RN_INT_22_a_refused_set_keeps_the_form_and_says_why", async () => {
    const refused = () =>
      problem(400, "connection_test_failed", "raw-title", { reason: "auth_invalid" });
    const client = await open(detailBackend({ shown: REPLACING, routes: { [PUT]: refused } }));
    const dialog = await openDialog();
    await fill(dialog);
    await save(dialog);

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      refusedConnectionText("auth_invalid"),
    );
    expect(await secretIn(dialog)).toHaveValue(SECRET);
    expect(dialog).not.toHaveTextContent(/raw-|auth_invalid/);
    // Kept only in the open form: the mutation that carried it is gone.
    expect(client.getMutationCache().getAll()).toHaveLength(0);
  });

  it("test_RF_INT_04_a_field_the_backend_refuses_goes_under_it", async () => {
    const invalid = () =>
      problem(400, "validation_error", "raw-title", {
        errors: [{ field: "credentials.client_id", code: "invalid", message: "raw-message" }],
      });
    await open(detailBackend({ shown: REPLACING, routes: { [PUT]: invalid } }));
    const dialog = await openDialog();
    await fill(dialog);
    await save(dialog);

    await waitFor(() => expect(clientIn(dialog)).toHaveAttribute("aria-invalid", "true"));
    expect(clientIn(dialog)).toHaveAccessibleDescription(
      SCHEMA_FIELD_ERRORS.invalid("Número de cliente"),
    );
    expect(dialog).not.toHaveTextContent(/raw-/);
  });

  it.each([
    ["forbidden", () => problem(403, "forbidden", "raw-title"), ERRORS.forbidden],
    [
      "suspended",
      () => problem(409, "organization_suspended", "raw-title"),
      ERRORS.organization_suspended,
    ],
    ["gone", () => problem(404, "not_found", "raw-title"), ERRORS.not_found],
    [
      "field_data_outdated",
      () => problem(409, "field_data_outdated", "raw-title"),
      FIELD_DATA_OUTDATED_TEXT,
    ],
    [
      "provider_not_registered",
      () => problem(409, "provider_not_registered", "raw-title"),
      PROVIDER_NOT_REGISTERED_TEXT,
    ],
  ])("test_RN_INT_04_a_final_refusal_%s_empties_the_form", async (_case, refuse, text) => {
    await open(detailBackend({ shown: REPLACING, routes: { [PUT]: refuse } }));
    const dialog = await openDialog();
    await fill(dialog);
    await save(dialog);

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(text);
    expect(JSON.stringify(forms.at(-1)!.getValues())).not.toContain(SECRET);
    expect(within(dialog).queryByLabelText(/Token de acceso/)).toBeNull();
    expect(within(dialog).queryByRole("button", { name: TEXTS.save })).toBeNull();
    expect(dialog).not.toHaveTextContent(/raw-/);
  });

  it("test_RN_INT_22_an_uncertain_answer_is_neither_failed_nor_saved", async () => {
    await open(
      detailBackend({
        shown: REPLACING,
        routes: { [PUT]: () => problem(502, "bff.upstream_unavailable", "raw-title") },
      }),
    );
    const dialog = await openDialog();
    await fill(dialog);
    await save(dialog);

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(ERRORS.uncertain.replace);
    expect(screen.queryByText(TEXTS.replaced)).toBeNull();
  });

  it("test_RN_INT_22_a_2xx_without_the_test_is_not_saved", async () => {
    await open(detailBackend({ shown: REPLACING, routes: { [PUT]: () => json(detail()) } }));
    const dialog = await openDialog();
    await fill(dialog);
    await save(dialog);

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(ERRORS.uncertain.replace);
    expect(screen.queryByText(TEXTS.replaced)).toBeNull();
  });

  it("test_RN_INT_22_a_conflict_after_an_uncertain_answer_does_not_invite_to_repeat", async () => {
    let calls = 0;
    const answers: Respond = () =>
      ++calls === 1
        ? Promise.reject(new TypeError("raw-network"))
        : problem(409, "conflict", "raw-title");
    await open(detailBackend({ shown: REPLACING, routes: { [PUT]: answers } }));
    const dialog = await openDialog();
    await fill(dialog);
    await save(dialog);
    await within(dialog).findByText(ERRORS.uncertain.replace);
    await save(dialog);

    expect(await within(dialog).findByText(ERRORS.maybeDone.replace)).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: TEXTS.save })).toBeNull();
    expect(within(dialog).queryByLabelText(/Token de acceso/)).toBeNull();
  });

  it("test_RN_INT_06_a_conflict_alone_asks_to_load_them_again", async () => {
    await open(
      detailBackend({
        shown: REPLACING,
        routes: { [PUT]: () => problem(409, "conflict", "raw-title") },
      }),
    );
    const dialog = await openDialog();
    await fill(dialog);
    await save(dialog);

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(ERRORS.conflict);
    expect(within(dialog).getByRole("button", { name: TEXTS.save })).toBeEnabled();
  });

  it("test_RF_INT_04_without_the_action_there_is_no_button", async () => {
    await open(detailBackend({ shown: detail({ allowed_actions: ["integration.update"] }) }));
    expect(screen.queryByRole("button", { name: TEXTS.replace })).toBeNull();
    expect(screen.queryByRole("button", { name: TEXTS.reactivate })).toBeNull();
  });

  it("test_RF_INT_06_a_disconnected_one_is_reactivated_with_the_same_form", async () => {
    const reactivated = () => savedAnswer("connected", null, { status: "active" });
    await open(
      detailBackend({ shown: DISCONNECTED, routes: { [`POST ${REACTIVATE}`]: reactivated } }),
    );
    expect(screen.queryByRole("button", { name: TEXTS.replace })).toBeNull();
    const dialog = await openDialog(TEXTS.reactivate, TEXTS.reactivateTitle);
    await fill(dialog);
    await save(dialog, TEXTS.reactivateSave);

    expect(await screen.findByText(TEXTS.reactivated)).toBeVisible();
    const [post] = sent("POST", REACTIVATE);
    expect(await post!.json()).toEqual({
      credentials: { api_token: SECRET, client_id: "cliente-2" },
    });
  });

  it("test_RF_INT_04_without_the_provider_in_the_catalog_nothing_is_asked", async () => {
    await open(detailBackend({ shown: REPLACING, catalog: () => json([]) }));
    const dialog = await openDialog();

    expect(await within(dialog).findByText(TEXTS.providerGone)).toBeVisible();
    expect(within(dialog).queryByLabelText(/Token de acceso/)).toBeNull();
    expect(within(dialog).queryByRole("button", { name: TEXTS.save })).toBeNull();
  });
});
