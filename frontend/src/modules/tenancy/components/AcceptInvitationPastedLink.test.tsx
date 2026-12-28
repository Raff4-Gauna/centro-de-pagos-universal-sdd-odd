import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRouter } from "next/navigation";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { INVITATION_TOKEN_KEY } from "../lib/invitation-token";
import { ACCEPT_INVITATION_TEXTS as TEXTS, AcceptInvitation } from "./AcceptInvitation";
import { json, problem } from "./branches.test-helpers";
import { ACME } from "./tenancy.test-helpers";

// AC-TEN-17 (UI), design.md §3.9, finding 10 of 02's verification.md §7: a link pasted into the
// tab that already shows "Aceptar invitación" changes only the fragment, so the browser keeps the
// page, which reads it as a new link. As in AcceptInvitation.test.tsx, the screen talks to a fake
// BFF through the real api-client. Obviously fake tokens.
type Respond = (request: Request) => Response | Promise<Response>;
const network = vi.hoisted(() => ({
  respond: (() => new Response(null, { status: 500 })) as Respond,
  requests: [] as Request[],
}));

vi.mock("next/navigation", () => ({ useRouter: vi.fn() }));
vi.mock("@/lib/api-client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api-client")>();
  const { BrowserRequest } = await import("./branches.test-helpers");
  return {
    ...actual,
    apiClient: actual.createApiClient({
      Request: BrowserRequest,
      readCsrfToken: () => "csrf-test-token",
      onSessionExpired: () => undefined,
      onOrganizationError: () => undefined,
      fetch: async (request: Request) => {
        network.requests.push(request.clone());
        return network.respond(request);
      },
    }),
  };
});

const TOKEN = "fake-invitation-token-for-tests";
const OTHER = "fake-second-invitation-token";
const ACCEPTED = {
  organization: { id: ACME.id, name: ACME.name },
  role: "operator",
  membership_id: "membership-of-the-accepted-link",
};
const BUSY = "Hay otra operación en curso";

const invalid = (reason: string) =>
  problem(400, "invitation_invalid", "Invitación inválida", { reason });

let queryClient: QueryClient;
const replace = vi.fn();

function renderScreen(hasSession = true) {
  return render(
    <QueryClientProvider client={queryClient}>
      <AcceptInvitation hasSession={hasSession} />
    </QueryClientProvider>,
  );
}

// Pasting a link: the URL changes and the browser fires `hashchange`. Inside `act`, so whatever
// the page does with it is drawn before the test's next line.
function pasteLink(url: string) {
  act(() => {
    window.history.replaceState(null, "", url);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
}

function stored(): string | null {
  return window.sessionStorage.getItem(INVITATION_TOKEN_KEY);
}

// The token of neither link is left in the URL or in the tab.
function expectNoTokenLeft() {
  expect(window.location.href).not.toContain(TOKEN);
  expect(window.location.href).not.toContain(OTHER);
  expect(window.location.hash).toBe("");
  expect(stored()).toBeNull();
}

beforeEach(() => {
  network.requests.length = 0;
  network.respond = () => json(ACCEPTED);
  queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  vi.mocked(useRouter).mockReturnValue({ push: vi.fn(), replace } as unknown as ReturnType<
    typeof useRouter
  >);
  window.history.replaceState(null, "", `/invitacion#token=${TOKEN}`);
});

afterEach(() => {
  window.sessionStorage.clear();
  window.history.replaceState(null, "", "/");
  replace.mockReset();
});

describe("AcceptInvitation, a link pasted into the same tab (AC-TEN-17, design.md §3.9)", () => {
  it("test_AC_TEN_17_a_second_link_pasted_in_the_tab_is_read_and_leaves_no_token", async () => {
    renderScreen();
    expect(await screen.findByText(TEXTS.accepted)).toBeInTheDocument();
    network.respond = () => invalid("email_mismatch");
    pasteLink(`/invitacion#token=${OTHER}`);
    expect(await screen.findByText(TEXTS.otherAccount)).toBeInTheDocument();
    expect(screen.queryByText(TEXTS.accepted)).not.toBeInTheDocument();
    expect(await network.requests[1]!.json()).toEqual({ token: OTHER });
    expectNoTokenLeft();
  });

  it("test_AC_TEN_17_a_link_pasted_after_not_found_is_read", async () => {
    window.history.replaceState(null, "", "/invitacion");
    renderScreen();
    expect(await screen.findByText(TEXTS.notFound)).toBeInTheDocument();
    pasteLink(`/invitacion#token=${TOKEN}`);
    expect(await screen.findByText(TEXTS.accepted)).toBeInTheDocument();
    expect(screen.queryByText(TEXTS.notFound)).not.toBeInTheDocument();
    expectNoTokenLeft();
  });

  it("test_AC_TEN_17_a_pasted_fragment_without_token_shows_not_found", async () => {
    renderScreen();
    expect(await screen.findByText(TEXTS.accepted)).toBeInTheDocument();
    // A URL left without a fragment is not a link: the page keeps what it shows.
    pasteLink("/invitacion");
    expect(screen.getByText(TEXTS.accepted)).toBeInTheDocument();
    pasteLink("/invitacion#otra=cosa");
    expect(await screen.findByText(TEXTS.notFound)).toBeInTheDocument();
    expect(network.requests).toHaveLength(1);
    expect(window.location.hash).toBe("");
  });

  it("test_AC_TEN_17_the_answer_to_an_earlier_link_is_not_shown", async () => {
    const answers: ((response: Response) => void)[] = [];
    network.respond = () => new Promise((resolve) => answers.push(resolve));
    renderScreen();
    await waitFor(() => expect(answers).toHaveLength(1));
    pasteLink(`/invitacion#token=${OTHER}`);
    await waitFor(() => expect(answers).toHaveLength(2));
    answers[0]!(json(ACCEPTED));
    const first = () =>
      queryClient.getMutationCache().find({ predicate: (m) => m.state.variables === TOKEN });
    await waitFor(() => expect(first()?.state.status).toBe("success"));
    expect(screen.queryByText(TEXTS.accepted)).not.toBeInTheDocument();
    expect(screen.getByRole("status", { name: TEXTS.loading })).toBeInTheDocument();
    answers[1]!(invalid("email_mismatch"));
    expect(await screen.findByText(TEXTS.otherAccount)).toBeInTheDocument();
    expectNoTokenLeft();
  });

  it("test_AC_TEN_17_retry_after_a_pasted_link_sends_that_link", async () => {
    renderScreen();
    expect(await screen.findByText(TEXTS.accepted)).toBeInTheDocument();
    network.respond = () => problem(503, "organization_busy", BUSY);
    pasteLink(`/invitacion#token=${OTHER}`);
    expect(await screen.findByText(BUSY)).toBeInTheDocument();

    network.respond = () => json(ACCEPTED);
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText(TEXTS.accepted)).toBeInTheDocument();
    expect(network.requests).toHaveLength(3);
    expect(await network.requests[2]!.json()).toEqual({ token: OTHER });
    expectNoTokenLeft();
  });

  it("test_AC_TEN_17_without_session_a_pasted_link_waits_in_the_tab", async () => {
    renderScreen(false);
    await waitFor(() => expect(replace).toHaveBeenCalledTimes(1));
    pasteLink(`/invitacion#token=${OTHER}`);
    await waitFor(() => expect(replace).toHaveBeenCalledTimes(2));
    expect(stored()).toBe(OTHER);
    expect(window.location.hash).toBe("");
    expect(network.requests).toHaveLength(0);
  });

  it("test_AC_TEN_17_a_link_pasted_after_leaving_the_page_sends_nothing", async () => {
    const view = renderScreen();
    expect(await screen.findByText(TEXTS.accepted)).toBeInTheDocument();
    view.unmount();
    pasteLink(`/invitacion#token=${OTHER}`);
    await new Promise((resolve) => window.setTimeout(resolve, 0));
    expect(network.requests).toHaveLength(1);
    expect(stored()).toBeNull();
  });
});
