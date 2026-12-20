import { describe, expect, it } from "vitest";

import { createApiClient } from "@/lib/api-client";
import { BrowserRequest, json } from "@/modules/tenancy/components/branches.test-helpers";

import { detail, ID } from "../components/integration-detail.test-helpers";
import { UnreadError } from "../lib/edit-integration-errors";
import { editIntegration } from "./useEditIntegration";

// The reading before the change and its answer (RF-INT-04, design.md §6.1), without a screen.
const base = { name: "Mostrador", configuration: {} };

function edit(read: object, saved: object) {
  const methods: string[] = [];
  const client = createApiClient({
    Request: BrowserRequest,
    onSessionExpired: () => undefined,
    onOrganizationError: () => undefined,
    fetch: async ({ method }: Request) => {
      methods.push(method);
      return json(method === "GET" ? read : saved);
    },
  });
  const target = { client, organizationId: crypto.randomUUID(), integrationId: ID };
  return { methods, result: editIntegration(target, { base, changes: { name: "Otra" } }) };
}

describe("editIntegration (RF-INT-04)", () => {
  it("test_RF_INT_04_a_2xx_without_the_integration_is_not_saved", async () => {
    const { methods, result } = edit(detail(), {});
    await expect(result).rejects.toThrow();
    expect(methods).toEqual(["GET", "PATCH"]);
  });

  it("test_RN_INT_20_without_management_nothing_is_sent", async () => {
    const { methods, result } = edit(detail({ management: undefined }), detail());
    await expect(result).rejects.toBeInstanceOf(UnreadError);
    expect(methods).toEqual(["GET"]);
  });
});
