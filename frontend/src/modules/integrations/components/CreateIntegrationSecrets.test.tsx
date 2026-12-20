import { onlineManager, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { UseFormReturn } from "react-hook-form";
import { afterEach, describe, expect, it, vi } from "vitest";

import { problem } from "@/modules/tenancy/components/branches.test-helpers";
import { ACME } from "@/modules/tenancy/components/tenancy.test-helpers";

import { refusedConnectionText } from "../lib/connection-messages";
import { REFUSAL_TEXTS } from "../lib/create-integration-refusal";
import {
  click,
  connect,
  connectBackend,
  createdAnswer,
  fillFields,
  pathOf,
  pick,
  reachFields,
  LONG_TEST,
  SECRET,
  secretInput,
} from "./create-integration.test-helpers";
import {
  CREATE_INTEGRATION_TEXTS as TEXTS,
  CreateIntegrationDialog,
} from "./CreateIntegrationDialog";

// Where the credentials are while "Conectar proveedor" works, and that they are nowhere once it
// ends (RN-INT-04, C-06, design.md §3.9 "Secretos en el navegador").
type Respond = (request: Request) => Response | Promise<Response>;
const network = vi.hoisted(() => ({
  respond: (() => new Response(null, { status: 500 })) as Respond,
  requests: [] as Request[],
}));
const forms = vi.hoisted(() => [] as UseFormReturn[]);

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
// The real form, kept to read its values after the dialog is gone.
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

const CONSOLE = ["log", "info", "warn", "error", "debug"] as const;
const formValues = () => JSON.stringify(forms.at(-1)!.getValues());

function open(respond: Respond) {
  network.respond = respond;
  // The app's defaults (5 minutes of cache): what leaves the cache does so by itself.
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const onClose = vi.fn();
  const view = render(
    <QueryClientProvider client={client}>
      <CreateIntegrationDialog organizationId={ACME.id} onClose={onClose} />
    </QueryClientProvider>,
  );
  return { client, onClose, ...view };
}

// The markup and every attribute of the page (selectors, session recorders, "save page"); the
// property `value` of the input is where the browser keeps what is typed, and is not in them.
function pageHolds(text: string): boolean {
  const root = document.documentElement;
  const attributes = [...root.querySelectorAll("*")].flatMap((element) => [...element.attributes]);
  return root.outerHTML.includes(text) || attributes.some(({ value }) => value.includes(text));
}

async function expectForgotten(client: QueryClient) {
  await waitFor(() => expect(client.getMutationCache().getAll()).toHaveLength(0));
  const queries = client.getQueryCache().getAll();
  expect(JSON.stringify(queries.map(({ queryKey, state }) => [queryKey, state]))).not.toContain(
    SECRET,
  );
}

afterEach(() => {
  onlineManager.setOnline(true);
  network.requests.length = 0;
  forms.length = 0;
});

describe("credentials in the browser (RN-INT-04, design.md §3.9)", () => {
  it.each([
    ["connected", () => createdAnswer({ result: "connected", reason: null })],
    ["untested", () => createdAnswer({ result: "connection_error", reason: "timeout" })],
    ["refused", () => problem(400, "connection_test_failed", "x", { reason: "auth_invalid" })],
    ["taken account", () => problem(409, "account_already_connected", "x")],
    ["suspended", () => problem(409, "organization_suspended", "x")],
    ["no answer", () => Promise.reject(new TypeError("x"))],
  ])(
    "test_RN_INT_04_the_secret_leaves_the_mutation_cache_with_the_dialog_open_%s",
    async (_case, create) => {
      const spies = CONSOLE.map((level) => vi.spyOn(console, level));
      const { client } = open(connectBackend({ create }));
      await connect();

      await expectForgotten(client);
      expect(screen.getByRole("dialog")).toBeVisible();
      for (const store of [window.localStorage, window.sessionStorage]) {
        expect(store).toHaveLength(0);
      }
      expect(window.location.href).not.toContain(SECRET);
      expect(spies.flatMap((spy) => spy.mock.calls).join()).not.toContain(SECRET);
      for (const request of network.requests) {
        expect(request.url).not.toContain(SECRET);
        expect(JSON.stringify([...request.headers])).not.toContain(SECRET);
      }
    },
    LONG_TEST,
  );

  it("test_RN_INT_04_the_secret_does_not_wait_for_what_is_read_again", async () => {
    const answer = connectBackend({});
    const { client } = open(answer);
    await reachFields();
    await fillFields();
    network.respond = (request) =>
      request.method === "GET" ? new Promise<Response>(() => undefined) : answer(request);
    await click(TEXTS.connect);

    expect(await screen.findByText(TEXTS.connected)).toBeVisible();
    await expectForgotten(client);
  });

  it("test_RN_INT_04_without_network_nothing_is_kept_to_be_sent_later", async () => {
    const { client } = open(connectBackend({ create: () => Promise.reject(new TypeError("x")) }));
    await reachFields();
    await fillFields();
    onlineManager.setOnline(false);
    await click(TEXTS.connect);

    expect(await screen.findByText(REFUSAL_TEXTS.uncertain)).toBeVisible();
    await expectForgotten(client);
    onlineManager.setOnline(true);
    expect(network.requests.filter(({ method }) => method === "POST")).toHaveLength(1);
  });

  it("test_RN_INT_04_the_form_is_empty_after_connecting", async () => {
    open(connectBackend({}));
    await connect();
    expect(await screen.findByText(TEXTS.connected)).toBeVisible();
    expect(formValues()).not.toContain(SECRET);
    expect(document.body.innerHTML).not.toContain(SECRET);
  });

  it("test_RN_INT_04_the_form_is_empty_after_a_refusal_without_a_second_try", async () => {
    open(connectBackend({ create: () => problem(403, "forbidden", "x") }));
    await connect();
    expect(await screen.findByText(REFUSAL_TEXTS.forbidden)).toBeVisible();
    expect(formValues()).not.toContain(SECRET);
    expect(document.body.innerHTML).not.toContain(SECRET);
  });

  it("test_RN_INT_04_a_refusal_to_correct_keeps_the_open_form_and_going_away_empties_it", async () => {
    const create = () => problem(400, "connection_test_failed", "x", { reason: "auth_invalid" });
    const { unmount } = open(connectBackend({ create }));
    await connect();
    expect((await secretInput()).value).toBe(SECRET);
    expect(formValues()).toContain(SECRET);

    // Closing the dialog and leaving the screen are the same for it: it is unmounted.
    unmount();
    expect(formValues()).not.toContain(SECRET);
  });

  it("test_RN_INT_04_the_typed_secret_is_in_no_attribute_while_the_form_is_open", async () => {
    const create = () => problem(400, "connection_test_failed", "x", { reason: "auth_invalid" });
    open(connectBackend({ create }));
    await reachFields();
    await fillFields();
    expect(pageHolds(SECRET)).toBe(false);

    // A refusal to correct keeps it in the field, and so does going back a step and forth again.
    await click(TEXTS.connect);
    await screen.findByText(refusedConnectionText("auth_invalid"));
    expect((await secretInput()).value).toBe(SECRET);
    expect(pageHolds(SECRET)).toBe(false);
    await click(TEXTS.back);
    await click(TEXTS.next);
    const input = await secretInput();
    expect(input.value).toBe(SECRET);
    expect(input.labels?.[0]).toHaveAttribute("data-shrink", "true");
    expect(pageHolds(SECRET)).toBe(false);
  });

  it("test_RN_INT_04_leaving_while_the_connection_is_tested_keeps_nothing", async () => {
    let answer: (response: Response) => void = () => undefined;
    const create = () => new Promise<Response>((resolve) => (answer = resolve));
    const { client, unmount } = open(connectBackend({ create }));
    await reachFields();
    await fillFields();
    await click(TEXTS.connect);
    await screen.findByText(TEXTS.testing);

    unmount();
    expect(formValues()).not.toContain(SECRET);
    answer(createdAnswer({ result: "connected", reason: null }));
    await expectForgotten(client);
  });

  it("test_RN_INT_04_another_provider_drops_what_was_typed_and_the_same_one_does_not", async () => {
    open(connectBackend({}));
    await reachFields();
    await fillFields();
    await click(TEXTS.back);
    await click(TEXTS.back);
    await pick("Proveedor Alfa");
    expect(formValues()).toContain(SECRET);
    await click(TEXTS.back);
    await pick("Proveedor Beta");

    expect(formValues()).not.toContain(SECRET);
    expect(formValues()).toContain("Mostrador");
  });

  it("test_RN_INT_04_the_form_never_submits_to_the_url", async () => {
    open(connectBackend({}));
    await reachFields();
    expect((await secretInput()).form).toHaveAttribute("method", "post");
    expect(network.requests.map(pathOf)).not.toContain("/");
  });
});
