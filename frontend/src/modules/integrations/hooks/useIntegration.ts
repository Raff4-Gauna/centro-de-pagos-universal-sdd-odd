"use client";

import { queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";

import {
  apiClient,
  type ApiClient,
  orgHeaderFromKey,
  organizationHeader,
  orgQueryKey,
} from "@/lib/api-client";
import { apiErrorFromResponse, type ApiError } from "@/lib/problem";
import { currentOrganizationQueryKey } from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";
import type { components } from "@/types/api";

import type { Integration } from "./useIntegrations";

// One integration of the active company (RF-INT-03, design.md §6.1, §6.5) and its connection test
// on demand (RF-INT-05, §4.4). The key is under `['org', orgId, 'integrations', …]`, so whatever
// reads the integrations again (an alta, a test) reads this one too.
export type ConnectionTestResult = components["schemas"]["ConnectionTestResult"];

export function integrationQueryKey(organizationId: string, integrationId: string) {
  return orgQueryKey(organizationId, "integrations", "detail", integrationId);
}

type IntegrationQueryKey = ReturnType<typeof integrationQueryKey>;

export async function fetchIntegration(
  client: ApiClient,
  queryKey: IntegrationQueryKey,
  signal?: AbortSignal,
): Promise<Integration> {
  const { data, response } = await client.GET("/api/integrations/{id}/", {
    params: { header: orgHeaderFromKey(queryKey), path: { id: queryKey[4] } },
    signal,
  });
  if (data === undefined) {
    throw await apiErrorFromResponse(response);
  }
  return data;
}

export function integrationQueryOptions(
  organizationId: string,
  integrationId: string,
  client: ApiClient = apiClient,
) {
  return queryOptions<Integration, ApiError, Integration, IntegrationQueryKey>({
    queryKey: integrationQueryKey(organizationId, integrationId),
    queryFn: ({ queryKey, signal }) => fetchIntegration(client, queryKey, signal),
  });
}

export function useIntegration(organizationId: string, integrationId: string) {
  return useQuery(integrationQueryOptions(organizationId, integrationId));
}

export async function testConnection(
  client: ApiClient,
  organizationId: string,
  integrationId: string,
): Promise<ConnectionTestResult> {
  const { data, response } = await client.POST("/api/integrations/{id}/test-connection/", {
    params: { header: organizationHeader(organizationId), path: { id: integrationId } },
  });
  // A 2xx without the status the test left is an unexpected response, never "connected".
  if (data?.connection_status === undefined) {
    throw await apiErrorFromResponse(response);
  }
  return data;
}

// "Probar conexión". It runs once per press: a second press before the first one is settled is
// ignored (the button is disabled one render later). `networkMode: "always"`: without network it
// fails at once instead of waiting paused and testing by itself later. Whatever the answer, every
// list and detail of the company's integrations (Inicio's too) and its `allowed_actions` are read
// again: a `409` writes the state too (design.md §4.2), and the company may have been suspended.
export function useTestConnection(
  organizationId: string,
  integrationId: string,
  client: ApiClient = apiClient,
) {
  const queryClient = useQueryClient();
  const running = useRef(false);
  const mutation = useMutation<ConnectionTestResult, Error, void>({
    mutationFn: () => testConnection(client, organizationId, integrationId),
    networkMode: "always",
    onSettled: () => {
      running.current = false;
      for (const queryKey of [
        orgQueryKey(organizationId, "integrations"),
        currentOrganizationQueryKey(organizationId),
      ]) {
        void queryClient.invalidateQueries({ queryKey });
      }
    },
  });
  const start = () => {
    if (!running.current) {
      running.current = true;
      mutation.mutate();
    }
  };
  return { ...mutation, start };
}
