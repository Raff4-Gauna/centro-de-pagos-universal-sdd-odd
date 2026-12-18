"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiClient, type ApiClient, organizationHeader, orgQueryKey } from "@/lib/api-client";
import { apiErrorFromResponse } from "@/lib/problem";
import { currentOrganizationQueryKey } from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";
import type { components } from "@/types/api";

import { providerCatalogQueryKey } from "./useProviderCatalog";

export type CreateIntegrationRequest = components["schemas"]["IntegrationCreateRequest"];

// What the `201` says about the test that ran on saving (RN-INT-22). The rest of the answer (the
// account, the webhook key) is dropped here: the list is read again.
export type ConnectedIntegration = Readonly<{
  id: string;
  name: string;
  connected: boolean;
  reason: string | null;
}>;

export async function createIntegration(
  client: ApiClient,
  organizationId: string,
  body: CreateIntegrationRequest,
): Promise<ConnectedIntegration> {
  const { data, response } = await client.POST("/api/integrations/", {
    params: { header: organizationHeader(organizationId) },
    body,
  });
  // A 2xx that does not say how the test went is an unexpected response, never "connected".
  if (data?.connection_test === undefined) {
    throw await apiErrorFromResponse(response);
  }
  const { result, reason } = data.connection_test;
  return { id: data.id, name: data.name, connected: result === "connected", reason };
}

// Connecting a provider (RF-INT-02). The variables of a mutation live in the MutationCache, and
// these carry credentials (design.md §3.9, C-06), so nothing keeps them once it is settled:
// - `gcTime: 0` and `reset()` on settling, with either answer: the mutation leaves the cache. Its
//   `error` and `data` go with it, so the caller reads them from `mutateAsync`;
// - what is read again is not awaited, or the variables would stay for as long as it takes;
// - `networkMode: "always"`: without network it fails at once. The default would pause it, with
//   the credentials in memory, and send it by itself when the network comes back.
// Read again, also after an error (the company may be suspended, the answer may have been lost):
// every list of integrations of the company, Inicio's too, its `allowed_actions` and the catalog.
export function useCreateIntegration(organizationId: string, client: ApiClient = apiClient) {
  const queryClient = useQueryClient();
  const mutation = useMutation<ConnectedIntegration, Error, CreateIntegrationRequest>({
    mutationFn: (body) => createIntegration(client, organizationId, body),
    gcTime: 0,
    networkMode: "always",
    onSettled: () => {
      mutation.reset();
      for (const queryKey of [
        orgQueryKey(organizationId, "integrations"),
        currentOrganizationQueryKey(organizationId),
        providerCatalogQueryKey(organizationId),
      ]) {
        void queryClient.invalidateQueries({ queryKey });
      }
    },
  });
  return mutation;
}
