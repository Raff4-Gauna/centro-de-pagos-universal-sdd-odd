import { describe, expect, it } from "vitest";

import type { OrganizationAction } from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";

import { SETTINGS_SECTIONS, visibleSections } from "./settings-sections";

function idsFor(...allowed: OrganizationAction[]): string[] {
  return visibleSections(new Set(allowed)).map(({ id }) => id);
}

describe("settings-sections (Q-434 a, design.md §3.9, 07 §5.3)", () => {
  it("test_Q_434_integrations_section_hidden_without_integration_provider_list", () => {
    // `member.list` alone (another module's action) does not open it.
    expect(idsFor("org.read", "branch.read", "member.list")).not.toContain("integrations");
    expect(idsFor()).not.toContain("integrations");
  });

  it("test_Q_434_integrations_section_listed_with_integration_provider_list", () => {
    expect(idsFor("integration_provider.list")).toContain("integrations");
    const section = SETTINGS_SECTIONS.find(({ id }) => id === "integrations");
    expect(section?.href).toBe("/configuracion/integraciones");
  });

  it("test_AC_TEN_34_each_section_follows_only_its_own_action", () => {
    expect(idsFor("integration_provider.list")).not.toContain("members");
    expect(idsFor("member.list")).toContain("members");
    expect(idsFor("member.list", "integration_provider.list")).toEqual(
      SETTINGS_SECTIONS.map(({ id }) => id),
    );
  });
});
