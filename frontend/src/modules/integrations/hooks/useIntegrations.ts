"use client";

import { queryOptions, useQuery } from "@tanstack/react-query";

import { apiClient, type ApiClient, orgHeaderFromKey, orgQueryKey } from "@/lib/api-client";
import { apiErrorFromResponse, type ApiError } from "@/lib/problem";
import type { components } from "@/types/api";

// The integrations of the active company (RF-INT-03, design.md §3.9, §6.5), all of them or the
// ones of one activity status, in the backend's order. `management` comes only for owner and
// admin; the summary (RN-INT-20), for every role. The query names its company from its own
// `['org', orgId, 'integrations', …]` key.
export type Integration = components["schemas"]["Integration"];

// "Todas / Activas / Inactivas / Desconectadas" of Configuración → `?status=` (none: all).
export const INTEGRATION_FILTERS = ["all", "active", "inactive", "disconnected"] as const;
export type IntegrationFilter = (typeof INTEGRATION_FILTERS)[number];

// `max_page_size` of HubPageNumberPagination (backend/apps/common/api/pagination.py).
export const INTEGRATIONS_PAGE_SIZE = 200;

export function integrationsQueryKey(organizationId: string, filter: IntegrationFilter) {
  return orgQueryKey(organizationId, "integrations", "list", filter);
}

type IntegrationsQueryKey = ReturnType<typeof integrationsQueryKey>;

export async function fetchIntegrations(
  client: ApiClient,
  queryKey: IntegrationsQueryKey,
  signal?: AbortSignal,
): Promise<Integration[]> {
  const filter = queryKey[4];
  const status = filter === "all" ? undefined : filter;
  const integrations: Integration[] = [];
  for (let page = 1; ; page += 1) {
    const { data, response } = await client.GET("/api/integrations/", {
      params: {
        header: orgHeaderFromKey(queryKey),
        query: { page, page_size: INTEGRATIONS_PAGE_SIZE, ...(status ? { status } : {}) },
      },
      signal,
    });
    if (data === undefined) {
      // A 2xx without the body of the contract: an unexpected response, never an empty list.
      throw await apiErrorFromResponse(response);
    }
    integrations.push(...data.results);
    // `count` bounds the loop too: a `next` that never ends cannot keep the tab reading.
    if (!data.next || data.results.length === 0 || integrations.length >= data.count) {
      return integrations;
    }
  }
}

export function integrationsQueryOptions(
  organizationId: string,
  filter: IntegrationFilter,
  client: ApiClient = apiClient,
) {
  return queryOptions<Integration[], ApiError, Integration[], IntegrationsQueryKey>({
    queryKey: integrationsQueryKey(organizationId, filter),
    queryFn: ({ queryKey, signal }) => fetchIntegrations(client, queryKey, signal),
  });
}

// Disabled while the tab has no company yet: a request without the header is never sent.
export function useIntegrations(organizationId: string | null, filter: IntegrationFilter = "all") {
  return useQuery({
    ...integrationsQueryOptions(organizationId ?? "", filter),
    enabled: organizationId !== null,
  });
}
