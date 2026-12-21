import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  CENTRO,
  currentOrganization,
  json,
  problem,
  READ_ACTIONS,
} from "@/modules/tenancy/components/branches.test-helpers";
import type { Branch } from "@/modules/tenancy/hooks/useBranches";
import type { OrganizationAction } from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";

import type { BranchLink } from "../hooks/useBranchLinks";
import type { Integration } from "../hooks/useIntegrations";
import { BRANCH_LINK_DIALOG_TEXTS as DIALOG } from "./BranchLinkDialog";
import { BRANCH_LINKS_TEXTS as PANEL } from "./BranchLinksPanel";
import {
  ALFA,
  BETA_PROVIDER,
  CATALOG,
  CURRENT,
  LIST,
  pathOf,
} from "./create-integration.test-helpers";
import { integration, pagedAnswer } from "./integrations.test-helpers";

// Fixtures of the detail of a branch and a fake BFF for it: the bodies follow the contract
// (specs/_contracts/openapi.yaml). MANAGED's provider manages Stores; PLAIN's does not.
type Respond = (request: Request) => Response | Promise<Response>;

export const BRANCH = `/api/branches/${CENTRO.id}/`;
export const LINKS = "/api/branch-links/";
export const CREATORS: OrganizationAction[] = [
  ...READ_ACTIONS,
  "integration_provider.list",
  "branch_link.create",
];

function summary(changes: Partial<Integration>): Integration {
  const shown = { ...integration({ id: crypto.randomUUID(), ...changes }) };
  delete shown.management;
  return shown;
}

export const MANAGED = summary({
  name: "Tienda",
  provider_code: ALFA.provider_code,
  provider_display_name: ALFA.display_name,
  capabilities: ["qr_payment", "pos_management"],
});
export const PLAIN = summary({
  name: "Feria",
  provider_code: BETA_PROVIDER.provider_code,
  provider_display_name: BETA_PROVIDER.display_name,
  capabilities: ["qr_payment"],
});
export const STORES = `/api/integrations/${MANAGED.id}/provider-stores/`;

export function branchLink(changes: Partial<BranchLink> = {}): BranchLink {
  return {
    id: crypto.randomUUID(),
    branch_id: CENTRO.id,
    integration_id: MANAGED.id,
    store_ref: "store-77",
    store_origin: "created",
    data: { area: "Planta baja" },
    is_active: true,
    deactivated_at: null,
    created_at: "2026-12-10T12:00:00Z",
    allowed_actions: ["branch_link.deactivate"],
    ...changes,
  };
}

type Answers = Readonly<{
  branch?: Branch | Respond;
  links?: readonly BranchLink[] | Respond;
  integrations?: readonly Integration[] | Respond;
  allowed?: OrganizationAction[];
  // Any other route, by `"<METHOD> <path>"`.
  routes?: Readonly<Record<string, Respond>>;
}>;

// One link per page: a screen that reads only the first page fails.
function linkPage(request: Request, links: readonly BranchLink[]): Response {
  const query = new URL(request.url).searchParams;
  const page = Number(query.get("page") ?? "1");
  const shown = links.filter(({ branch_id }) => branch_id === query.get("branch_id"));
  return json({
    count: shown.length,
    next: page < shown.length ? `${LINKS}?page=${page + 1}` : null,
    previous: null,
    results: shown.slice(page - 1, page),
  });
}

export function branchBackend({
  branch = CENTRO,
  links = [],
  integrations = [MANAGED, PLAIN],
  allowed = CREATORS,
  routes = {},
}: Answers = {}): Respond {
  return (request) => {
    const route = `${request.method} ${pathOf(request)}`;
    if (Object.hasOwn(routes, route)) {
      return routes[route]!(request);
    }
    switch (route) {
      case `GET ${CURRENT}`:
        return json(currentOrganization(allowed));
      case `GET ${CATALOG}`:
        return allowed.includes("integration_provider.list")
          ? json([ALFA, BETA_PROVIDER])
          : problem(403, "forbidden", "raw-title");
      case `GET ${BRANCH}`:
        return typeof branch === "function" ? branch(request) : json(branch);
      case `GET ${LINKS}`:
        return typeof links === "function" ? links(request) : linkPage(request, links);
      case `GET ${LIST}`:
        return typeof integrations === "function"
          ? integrations(request)
          : pagedAnswer(request, integrations);
      default:
        return problem(404, "not_found", "raw-title");
    }
  };
}

// Steps of "Vincular integración".
export async function openLinkDialog() {
  await userEvent.click(await screen.findByRole("button", { name: PANEL.create }));
  return screen.findByRole("dialog", { name: DIALOG.title });
}

export async function choose(dialog: HTMLElement, label: string, option: string) {
  const field = await within(dialog).findByRole("combobox", { name: new RegExp(label) });
  await userEvent.click(field);
  await userEvent.click(await screen.findByRole("option", { name: new RegExp(option) }));
}

export const pickIntegration = (dialog: HTMLElement, name: string) =>
  choose(dialog, DIALOG.integration, name);

export async function pickMode(dialog: HTMLElement, name: string) {
  await userEvent.click(await within(dialog).findByRole("radio", { name }));
}

export async function submitLink(dialog: HTMLElement) {
  await userEvent.click(within(dialog).getByRole("button", { name: DIALOG.save }));
}

export async function fillArea(dialog: HTMLElement) {
  await userEvent.type(await within(dialog).findByLabelText(/Zona del vínculo/), "Planta baja", {
    delay: null,
  });
}
