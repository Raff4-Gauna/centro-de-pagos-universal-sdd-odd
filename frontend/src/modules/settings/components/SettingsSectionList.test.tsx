import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SettingsError from "@/app/(dashboard)/configuracion/error";
import SettingsLoading from "@/app/(dashboard)/configuracion/loading";
import SettingsPage from "@/app/(dashboard)/configuracion/page";
import {
  currentOrganization,
  MANAGE_ACTIONS,
  READ_ACTIONS,
} from "@/modules/tenancy/components/branches.test-helpers";
import { ACME, activeOrganizationResult } from "@/modules/tenancy/components/tenancy.test-helpers";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";
import {
  type OrganizationAction,
  useCurrentOrganizationDetails,
} from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";

import { moduleChipLabel } from "../settings-sections";
import {
  SECTION_UNAVAILABLE_TEXT,
  SETTINGS_LIST_LABEL,
  SETTINGS_TITLE,
} from "./SettingsSectionList";

vi.mock("@/modules/tenancy/context/ActiveOrgProvider", () => ({
  useActiveOrganization: vi.fn(),
}));
vi.mock("@/modules/tenancy/hooks/useCurrentOrganizationDetails", async (importOriginal) => ({
  ...(await importOriginal<
    typeof import("@/modules/tenancy/hooks/useCurrentOrganizationDetails")
  >()),
  useCurrentOrganizationDetails: vi.fn(),
}));

// The active company's `allowed_actions`, as `GET /api/organizations/current/` would bring them;
// `undefined`: still loading (or failed).
function companyAllows(allowed: OrganizationAction[] | undefined) {
  vi.mocked(useCurrentOrganizationDetails).mockReturnValue({
    data: allowed === undefined ? undefined : currentOrganization(allowed),
  } as unknown as ReturnType<typeof useCurrentOrganizationDetails>);
}

beforeEach(() => {
  vi.mocked(useActiveOrganization).mockReturnValue(activeOrganizationResult(ACME.id));
  companyAllows([...MANAGE_ACTIONS, "member.list", "integration_provider.list"]);
});

// 07 §5.3: each section of the Hub with the chip of the module that implements it.
const EXPECTED = [
  ["Mi perfil", "Módulo 01"],
  ["Seguridad", "Módulo 01"],
  ["Colaboradores", "Módulo 02"],
  ["Datos de la empresa", "Módulo 02"],
  ["Sucursales y cajas", "Módulos 02 y 04"],
  ["Integraciones", "Módulo 04"],
  ["Costos y comisiones", "Módulo 08"],
  ["Dispositivos", "Módulos 12 y 14"],
  ["API / Puente ERP", "Módulo 11"],
] as const;

// The sections whose module already shipped their page.
const ENABLED = new Set<string>([
  "Mi perfil",
  "Seguridad",
  "Colaboradores",
  "Datos de la empresa",
  "Sucursales y cajas",
  "Integraciones",
]);

describe("Configuración (AC-PLT-28, spec §14, 07 §5.3)", () => {
  it("test_AC_PLT_28_settings_lists_nine_sections_with_module_chip", () => {
    render(<SettingsPage />);
    expect(screen.getByRole("heading", { level: 1, name: SETTINGS_TITLE })).toBeInTheDocument();
    const list = screen.getByRole("list", { name: SETTINGS_LIST_LABEL });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(9);
    items.forEach((item, index) => {
      const [title, chip] = EXPECTED[index];
      expect(item).toHaveTextContent(title);
      expect(item).toHaveTextContent(chip);
      if (ENABLED.has(title)) return;
      expect(item).toHaveAccessibleName(title);
      expect(item).toHaveAttribute("aria-disabled", "true");
      expect(item).toHaveTextContent(SECTION_UNAVAILABLE_TEXT);
      // Disabled means nothing to activate: no links nor buttons inside a section.
      expect(within(item).queryByRole("link")).toBeNull();
      expect(within(item).queryByRole("button")).toBeNull();
    });
  });

  it("test_RF_IDA_06_settings_profile_section_links_to_mi_perfil", () => {
    render(<SettingsPage />);
    const list = screen.getByRole("list", { name: SETTINGS_LIST_LABEL });
    const [profile] = within(list).getAllByRole("listitem");
    expect(profile).not.toHaveAttribute("aria-disabled");
    expect(profile).not.toHaveTextContent(SECTION_UNAVAILABLE_TEXT);
    // Without language (Q-115).
    expect(profile).not.toHaveTextContent(/idioma/i);
    const link = within(profile!).getByRole("link", { name: /Mi perfil/ });
    expect(link).toHaveAttribute("href", "/configuracion/perfil");
  });

  it("test_AC_IDA_33_settings_security_section_links_to_seguridad", () => {
    render(<SettingsPage />);
    const list = screen.getByRole("list", { name: SETTINGS_LIST_LABEL });
    const security = within(list).getAllByRole("listitem")[1]!;
    expect(security).not.toHaveAttribute("aria-disabled");
    expect(security).not.toHaveTextContent(SECTION_UNAVAILABLE_TEXT);
    const link = within(security).getByRole("link", { name: /Seguridad/ });
    expect(link).toHaveAttribute("href", "/configuracion/seguridad");
  });

  it("test_RF_TEN_03_settings_company_section_links_to_empresa", () => {
    // Every role reads the company's data: the section does not wait for the actions.
    companyAllows(undefined);
    render(<SettingsPage />);
    const list = screen.getByRole("list", { name: SETTINGS_LIST_LABEL });
    const company = within(list).getByText("Datos de la empresa").closest("li")!;
    expect(company).not.toHaveAttribute("aria-disabled");
    expect(company).not.toHaveTextContent(SECTION_UNAVAILABLE_TEXT);
    const link = within(company).getByRole("link", { name: /Datos de la empresa/ });
    expect(link).toHaveAttribute("href", "/configuracion/empresa");
  });

  it("test_RF_TEN_06_settings_branches_section_links_to_sucursales", () => {
    render(<SettingsPage />);
    const list = screen.getByRole("list", { name: SETTINGS_LIST_LABEL });
    const branches = within(list).getAllByRole("listitem")[4]!;
    expect(branches).not.toHaveAttribute("aria-disabled");
    expect(branches).not.toHaveTextContent(SECTION_UNAVAILABLE_TEXT);
    const link = within(branches).getByRole("link", { name: /Sucursales y cajas/ });
    expect(link).toHaveAttribute("href", "/configuracion/sucursales");
  });

  it("test_RF_TEN_04_settings_members_section_links_to_colaboradores", () => {
    render(<SettingsPage />);
    const list = screen.getByRole("list", { name: SETTINGS_LIST_LABEL });
    const members = within(list).getAllByRole("listitem")[2]!;
    expect(members).not.toHaveAttribute("aria-disabled");
    const link = within(members).getByRole("link", { name: /Colaboradores/ });
    expect(link).toHaveAttribute("href", "/configuracion/colaboradores");
  });

  it("test_AC_TEN_34_settings_members_section_hidden_without_member_list", () => {
    companyAllows([...READ_ACTIONS, "integration_provider.list"]);
    render(<SettingsPage />);
    const list = screen.getByRole("list", { name: SETTINGS_LIST_LABEL });
    expect(within(list).getAllByRole("listitem")).toHaveLength(8);
    expect(within(list).queryByText("Colaboradores")).toBeNull();
  });

  it("test_AC_TEN_34_settings_members_section_hidden_while_actions_are_unknown", () => {
    companyAllows(undefined);
    render(<SettingsPage />);
    const list = screen.getByRole("list", { name: SETTINGS_LIST_LABEL });
    expect(within(list).queryByText("Colaboradores")).toBeNull();
    expect(within(list).queryByText("Integraciones")).toBeNull();
    // The other sections do not wait for the company.
    expect(within(list).getAllByRole("listitem")).toHaveLength(7);
  });

  it("test_Q_434_settings_integrations_section_links_to_integraciones", () => {
    companyAllows([...READ_ACTIONS, "integration_provider.list"]);
    render(<SettingsPage />);
    const list = screen.getByRole("list", { name: SETTINGS_LIST_LABEL });
    const link = within(list).getByRole("link", { name: /Integraciones/ });
    expect(link).toHaveAttribute("href", "/configuracion/integraciones");
    expect(link.closest("li")).not.toHaveTextContent(SECTION_UNAVAILABLE_TEXT);
  });

  it("test_Q_434_settings_integrations_section_hidden_without_its_action", () => {
    companyAllows([...MANAGE_ACTIONS, "member.list"]);
    render(<SettingsPage />);
    const list = screen.getByRole("list", { name: SETTINGS_LIST_LABEL });
    expect(within(list).queryByText("Integraciones")).toBeNull();
    expect(within(list).getAllByRole("listitem")).toHaveLength(8);
  });

  it("test_AC_PLT_28_settings_module_chip_label_joins_modules", () => {
    expect(moduleChipLabel(["04"])).toBe("Módulo 04");
    expect(moduleChipLabel(["02", "05"])).toBe("Módulos 02 y 05");
    expect(moduleChipLabel(["01", "02", "05"])).toBe("Módulos 01, 02 y 05");
  });

  it("test_AC_PLT_28_settings_loading_shows_page_skeleton", () => {
    render(<SettingsLoading />);
    const status = screen.getByRole("status", { name: "Cargando" });
    expect(status).toHaveAttribute("aria-busy", "true");
    expect(status).toHaveAttribute("data-variant", "table");
  });

  it("test_AC_PLT_28_settings_route_error_shows_retry", async () => {
    const reset = vi.fn();
    const internal = "relation integrations_integration does not exist";
    render(<SettingsError error={new Error(internal)} reset={reset} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(/Configuración/);
    // The raw error message never reaches the screen (C-08).
    expect(alert).not.toHaveTextContent(internal);
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(reset).toHaveBeenCalledTimes(1);
  });
});
