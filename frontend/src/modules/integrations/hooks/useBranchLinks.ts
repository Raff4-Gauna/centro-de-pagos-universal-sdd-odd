"use client";

import { queryOptions, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  apiClient,
  type ApiClient,
  organizationHeader,
  orgHeaderFromKey,
  orgQueryKey,
} from "@/lib/api-client";
import { apiErrorFromResponse, type ApiError } from "@/lib/problem";
import { branchesScopeKey } from "@/modules/tenancy/hooks/useBranches";
import type { components } from "@/types/api";

import { type Outcome, useIntegrationAction } from "./useIntegrationLifecycle";
import { INTEGRATIONS_PAGE_SIZE } from "./useIntegrations";

// The links of a branch with the integrations of the active company (RF-INT-10, RN-INT-23,
// design.md §3.9, §6.1), active or not: list, create, deactivate and reactivate. The key is under
// `['org', orgId, 'integrations', …]`, so whatever reads the integrations again reads them too.
export type BranchLink = components["schemas"]["BranchLink"];
export type StoreMode = components["schemas"]["StoreModeEnum"];
export type BranchLinkAction = "deactivate" | "reactivate";
export type NewBranchLink = Omit<
  components["schemas"]["BranchLinkCreateRequest"],
  "integration_id"
>;

export function branchLinksQueryKey(organizationId: string, branchId: string) {
  return orgQueryKey(organizationId, "integrations", "branch-links", branchId);
}

type BranchLinksQueryKey = ReturnType<typeof branchLinksQueryKey>;

export async function fetchBranchLinks(
  client: ApiClient,
  queryKey: BranchLinksQueryKey,
  signal?: AbortSignal,
): Promise<BranchLink[]> {
  const links: BranchLink[] = [];
  for (let page = 1; ; page += 1) {
    const { data, response } = await client.GET("/api/branch-links/", {
      params: {
        header: orgHeaderFromKey(queryKey),
        query: { branch_id: queryKey[4], page, page_size: INTEGRATIONS_PAGE_SIZE },
      },
      signal,
    });
    if (data === undefined) {
      // A 2xx without the body of the contract: an unexpected response, never an empty list.
      throw await apiErrorFromResponse(response);
    }
    links.push(...data.results);
    // `count` bounds the loop too: a `next` that never ends cannot keep the tab reading.
    if (!data.next || data.results.length === 0 || links.length >= data.count) {
      return links;
    }
  }
}

export function branchLinksQueryOptions(
  organizationId: string,
  branchId: string,
  client: ApiClient = apiClient,
) {
  return queryOptions<BranchLink[], ApiError, BranchLink[], BranchLinksQueryKey>({
    queryKey: branchLinksQueryKey(organizationId, branchId),
    queryFn: ({ queryKey, signal }) => fetchBranchLinks(client, queryKey, signal),
  });
}

export function useBranchLinks(organizationId: string, branchId: string) {
  return useQuery(branchLinksQueryOptions(organizationId, branchId));
}

type Target = Readonly<{ client: ApiClient; organizationId: string; integrationId: string }>;

// A 2xx without the link is an unexpected response, never "done".
async function requireLink(data: BranchLink | undefined, response: Response): Promise<void> {
  if (data?.id === undefined) {
    throw await apiErrorFromResponse(response);
  }
}

export async function createBranchLink(
  { client, organizationId, integrationId }: Target,
  link: NewBranchLink,
): Promise<void> {
  const { data, response } = await client.POST("/api/branch-links/", {
    params: { header: organizationHeader(organizationId) },
    body: { ...link, integration_id: integrationId },
  });
  await requireLink(data, response);
}

export async function changeBranchLink(
  { client, organizationId }: Target,
  { linkId, action }: Readonly<{ linkId: string; action: BranchLinkAction }>,
): Promise<void> {
  const route = `/api/branch-links/{id}/${action}/` as const;
  const { data, response } = await client.POST(route, {
    params: { header: organizationHeader(organizationId), path: { id: linkId } },
  });
  await requireLink(data, response);
}

// An action on a link, with the rules of `useIntegrationAction`: once per press, never paused,
// nothing kept in the cache, and the integrations, their links and the `allowed_actions` read
// again whatever the answer. The branches too: the answer may be that this one was deactivated.
export function useBranchLinkAction<Variables>(
  organizationId: string,
  integrationId: string,
  run: (target: Target, variables: Variables) => Promise<void>,
) {
  const queryClient = useQueryClient();
  const action = useIntegrationAction(organizationId, integrationId, run);
  const start = async (variables: Variables): Promise<Outcome<void> | undefined> => {
    const outcome = await action.start(variables);
    if (outcome !== undefined) {
      void queryClient.invalidateQueries({ queryKey: branchesScopeKey(organizationId) });
    }
    return outcome;
  };
  return { pending: action.pending, start };
}
