"use client";

import { useQuery } from "@tanstack/react-query";

import { apiClient, type ApiClient, orgHeaderFromKey, orgQueryKey } from "@/lib/api-client";
import { apiErrorFromResponse, type ApiError } from "@/lib/problem";
import type { components } from "@/types/api";

// What the provider has, to import it (RF-INT-10, design.md §6.1). Each read goes to the provider
// and spends the quota of the integration (30 a minute, Q-444): it is asked for only with
// `search()`, on a press, one at a time, and a failure is not tried again by itself. The key is
// not under `'integrations'`, so reading those again never reads this, and nothing is kept once
// the list leaves the screen.
export type ProviderResource = components["schemas"]["ProviderResource"];

export function providerStoresQueryKey(organizationId: string, integrationId: string) {
  return orgQueryKey(organizationId, "provider-stores", integrationId);
}

type ProviderStoresQueryKey = ReturnType<typeof providerStoresQueryKey>;

export async function fetchProviderStores(
  client: ApiClient,
  queryKey: ProviderStoresQueryKey,
  signal?: AbortSignal,
): Promise<ProviderResource[]> {
  const { data, response } = await client.GET("/api/integrations/{id}/provider-stores/", {
    params: { header: orgHeaderFromKey(queryKey), path: { id: queryKey[3] } },
    signal,
  });
  if (!Array.isArray(data)) {
    throw await apiErrorFromResponse(response);
  }
  return data;
}

export function useProviderStores(organizationId: string, integrationId: string) {
  const query = useQuery<ProviderResource[], ApiError, ProviderResource[], ProviderStoresQueryKey>({
    queryKey: providerStoresQueryKey(organizationId, integrationId),
    queryFn: ({ queryKey, signal }) => fetchProviderStores(apiClient, queryKey, signal),
    enabled: false,
    retry: false,
    gcTime: 0,
    networkMode: "always",
  });
  // A second press while one is out joins it instead of asking again.
  const search = () => void query.refetch({ cancelRefetch: false });
  return { stores: query.data, error: query.error, searching: query.isFetching, search };
}
