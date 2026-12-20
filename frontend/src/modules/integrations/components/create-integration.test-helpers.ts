import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  currentOrganization,
  json,
  problem,
  READ_ACTIONS,
} from "@/modules/tenancy/components/branches.test-helpers";
import type { OrganizationAction } from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";
import type { components } from "@/types/api";

import type { Integration } from "../hooks/useIntegrations";
import type { Provider } from "../hooks/useProviderCatalog";
import { fieldSpec } from "../lib/schema.test-helpers";
import { CREATE_INTEGRATION_TEXTS } from "./CreateIntegrationDialog";
import { STEP_TEXTS } from "./CreateIntegrationSteps";
import { integration, pagedAnswer } from "./integrations.test-helpers";

// Fixtures and steps of the tests of "Conectar proveedor". The two providers are invented, with
// different names, environments and fields: whatever the dialog shows came from the catalog.
type Respond = (request: Request) => Response | Promise<Response>;
type Created = components["schemas"]["IntegrationCreated"];

export const CURRENT = "/api/organizations/current/";
export const CATALOG = "/api/integration-providers/";
export const LIST = "/api/integrations/";
export const SECRET = "fake-secret-token";

export const READERS: OrganizationAction[] = [...READ_ACTIONS, "integration_provider.list"];
export const MANAGERS: OrganizationAction[] = [...READERS, "integration.create"];

export const ALFA: Provider = {
  provider_code: "alfa",
  display_name: "Proveedor Alfa",
  environments: ["test", "production"],
  capabilities: [],
  fields: {
    credentials: [
      fieldSpec({ name: "api_token", label: "Token de acceso", secret: true }),
      fieldSpec({ name: "client_id", label: "Número de cliente" }),
    ],
    configuration: [fieldSpec({ name: "legend", label: "Leyenda", required: false })],
    branch_link: [fieldSpec({ name: "area", label: "Zona del vínculo" })],
  },
};
export const BETA_PROVIDER: Provider = {
  provider_code: "beta",
  display_name: "Proveedor Beta",
  environments: ["production"],
  capabilities: [],
  fields: {
    credentials: [fieldSpec({ name: "signing_key", label: "Clave de firma", secret: true })],
    configuration: [],
    branch_link: [],
  },
};

export const pathOf = (request: Request) => new URL(request.url).pathname;

export function createdAnswer(test: Created["connection_test"], name = "Mostrador"): Response {
  return json({ ...integration({ id: "created-id", name }), connection_test: test }, 201);
}

type Answers = Readonly<{
  create?: Respond;
  allowed?: OrganizationAction[];
  catalog?: Respond;
  list?: readonly Integration[];
}>;

export function connectBackend({ create, allowed = MANAGERS, catalog, list = [] }: Answers) {
  return (request: Request): Response | Promise<Response> => {
    switch (`${request.method} ${pathOf(request)}`) {
      case `GET ${CURRENT}`:
        return json(currentOrganization(allowed));
      case `GET ${CATALOG}`:
        return catalog ? catalog(request) : json([ALFA, BETA_PROVIDER]);
      case `GET ${LIST}`:
        return pagedAnswer(request, list);
      case `POST ${LIST}`:
        return create ? create(request) : createdAnswer({ result: "connected", reason: null });
      default:
        return problem(404, "not_found", "No encontrado");
    }
  };
}

export const button = (name: string) =>
  within(screen.getByRole("dialog")).getByRole("button", { name });
export const click = (name: string) => userEvent.click(button(name));
export const secretInput = () => screen.findByLabelText<HTMLInputElement>(/Token de acceso/);
export const nameInput = () => screen.findByLabelText<HTMLInputElement>(/^Nombre/);

export async function pick(provider: string) {
  await userEvent.click(await screen.findByRole("button", { name: provider }));
}

export async function chooseEnvironment(label: string) {
  await userEvent.click(screen.getByRole("combobox", { name: /Ambiente/ }));
  await userEvent.click(await screen.findByRole("option", { name: label }));
}

// Every key is still typed, without giving up the turn after each one.
const FAST = { delay: null };
// For the tests that go all the way: on a loaded machine they pass the 5 s of vitest.
export const LONG_TEST = 20_000;

export async function reachFields(name = "Mostrador") {
  await pick("Proveedor Alfa");
  await userEvent.type(await nameInput(), name, FAST);
  await chooseEnvironment("Pruebas");
  await click(CREATE_INTEGRATION_TEXTS.next);
  await screen.findByRole("heading", { name: STEP_TEXTS.fields("Proveedor Alfa") });
}

export async function fillFields() {
  await userEvent.type(await secretInput(), SECRET, FAST);
  await userEvent.type(screen.getByLabelText(/Número de cliente/), "cliente-1", FAST);
}

// From the catalog to the answer of the request.
export async function connect() {
  await reachFields();
  await fillFields();
  await click(CREATE_INTEGRATION_TEXTS.connect);
  await waitFor(() =>
    expectIdle(screen.queryByText(CREATE_INTEGRATION_TEXTS.testing), screen.getByRole("dialog")),
  );
}

function expectIdle(testing: HTMLElement | null, dialog: HTMLElement) {
  if (testing !== null || within(dialog).queryAllByRole("progressbar").length > 0) {
    throw new Error("the connection is still being tested");
  }
}
