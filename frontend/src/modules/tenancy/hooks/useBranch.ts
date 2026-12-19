"use client";

import { queryOptions, useQuery } from "@tanstack/react-query";

import { apiClient, type ApiClient, orgHeaderFromKey, orgQueryKey } from "@/lib/api-client";
import { apiErrorFromResponse, type ApiError } from "@/lib/problem";

import type { Branch } from "./useBranches";

// One branch of the active company, active or not (RF-TEN-06). The key is under
// `['org', orgId, 'branches', …]` (`branchesScopeKey`), so whatever reads the branches again
// (editing, deactivating) reads this one too.
export function branchQueryKey(organizationId: string, branchId: string) {
  return orgQueryKey(organizationId, "branches", "detail", branchId);
}

type BranchQueryKey = ReturnType<typeof branchQueryKey>;

export async function fetchBranch(
  client: ApiClient,
  queryKey: BranchQueryKey,
  signal?: AbortSignal,
): Promise<Branch> {
  const { data, response } = await client.GET("/api/branches/{id}/", {
    params: { header: orgHeaderFromKey(queryKey), path: { id: queryKey[4] } },
    signal,
  });
  if (data === undefined) {
    throw await apiErrorFromResponse(response);
  }
  return data;
}

export function branchQueryOptions(
  organizationId: string,
  branchId: string,
  client: ApiClient = apiClient,
) {
  return queryOptions<Branch, ApiError, Branch, BranchQueryKey>({
    queryKey: branchQueryKey(organizationId, branchId),
    queryFn: ({ queryKey, signal }) => fetchBranch(client, queryKey, signal),
  });
}

export function useBranch(organizationId: string, branchId: string) {
  return useQuery(branchQueryOptions(organizationId, branchId));
}
