import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import HomeError from "@/app/(dashboard)/inicio/error";
import HomeLoading from "@/app/(dashboard)/inicio/loading";
import HomePage from "@/app/(dashboard)/inicio/page";
import { STATUS_CARDS_TEXTS } from "@/modules/integrations/components/IntegrationStatusCards";
import { useIntegrations } from "@/modules/integrations/hooks/useIntegrations";
import { activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";

import { HOME_TITLE } from "./HomeEmpty";

// The empty Inicio is the one of its integration cards (SPEC-04), here with no integrations; the
// cards have their own tests (IntegrationStatusCards.test.tsx).
vi.mock("@/modules/integrations/hooks/useIntegrations", () => ({ useIntegrations: vi.fn() }));
vi.mock("@/modules/tenancy/context/ActiveOrgProvider", () => ({
  useActiveOrganization: () => activeOrganizationResult(null),
}));

// The invitations notice of Inicio has its own tests (PendingInvitationsNotice.test.tsx).
vi.mock("@/modules/tenancy/components/PendingInvitationsNotice", () => ({
  PendingInvitationsNotice: () => null,
}));

describe("Inicio (AC-PLT-28, spec §14, 07 §2)", () => {
  it("test_AC_PLT_28_home_shows_empty_state_never_blank", () => {
    vi.mocked(useIntegrations).mockReturnValue({
      data: [],
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useIntegrations>);
    render(<HomePage />);
    expect(screen.getByRole("heading", { level: 1, name: HOME_TITLE })).toBeInTheDocument();
    const empty = screen.getByRole("region", { name: STATUS_CARDS_TEXTS.empty });
    expect(empty).toHaveTextContent(STATUS_CARDS_TEXTS.emptyDescription);
  });

  it("test_AC_PLT_28_home_loading_shows_page_skeleton", () => {
    render(<HomeLoading />);
    expect(screen.getByRole("status", { name: "Cargando" })).toHaveAttribute("aria-busy", "true");
  });

  it("test_AC_PLT_28_route_error_shows_notice_with_retry", async () => {
    const reset = vi.fn();
    const internal = "relation organizations_branch does not exist";
    render(<HomeError error={new Error(internal)} reset={reset} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(/Inicio/);
    // The raw error message never reaches the screen (C-08).
    expect(alert).not.toHaveTextContent(internal);
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(reset).toHaveBeenCalledTimes(1);
  });
});
