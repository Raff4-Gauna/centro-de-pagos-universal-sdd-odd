"use client";

import { queryOptions, useQuery } from "@tanstack/react-query";

import { apiClient, type ApiClient, orgHeaderFromKey, orgQueryKey } from "@/lib/api-client";
import { apiErrorFromResponse, type ApiError } from "@/lib/problem";
import type { components } from "@/types/api";

// The providers the active company may connect, each with the fields its adapter declares
// (RF-INT-01, design.md §6.1). It is the only place the UI learns about a provider from, and it
// brings no value of any integration. The key is not under `'integrations'`: connecting one does
// not change the catalog.
export type Provider = components["schemas"]["Provider"];

export function providerCatalogQueryKey(organizationId: string) {
  return orgQueryKey(organizationId, "integration-providers");
}

type ProviderCatalogQueryKey = ReturnType<typeof providerCatalogQueryKey>;

export async function fetchProviderCatalog(
  client: ApiClient,
  queryKey: ProviderCatalogQueryKey,
  signal?: AbortSignal,
): Promise<Provider[]> {
  const { data, response } = await client.GET("/api/integration-providers/", {
    params: { header: orgHeaderFromKey(queryKey) },
    signal,
  });
  if (data === undefined) {
    // A 2xx without the body of the contract: an unexpected response, never an empty catalog.
    throw await apiErrorFromResponse(response);
  }
  return data;
}

export function providerCatalogQueryOptions(organizationId: string, client: ApiClient = apiClient) {
  return queryOptions<Provider[], ApiError, Provider[], ProviderCatalogQueryKey>({
    queryKey: providerCatalogQueryKey(organizationId),
    queryFn: ({ queryKey, signal }) => fetchProviderCatalog(client, queryKey, signal),
  });
}

// Disabled with `null`: a role that does not read the catalog never asks for it. `fresh`: read again
// on mounting, however recent the one in the cache is (`isFetchedAfterMount` says it arrived).
export function useProviderCatalog(
  organizationId: string | null,
  { fresh = false }: Readonly<{ fresh?: boolean }> = {},
) {
  return useQuery({
    ...providerCatalogQueryOptions(organizationId ?? ""),
    enabled: organizationId !== null,
    ...(fresh ? { refetchOnMount: "always" as const } : {}),
  });
}
