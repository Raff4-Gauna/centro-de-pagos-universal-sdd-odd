"use client";

import { queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";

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

import { isUncertain } from "../lib/uncertain";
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
// `settledAt()` is when the last answer arrived (null while a test runs), taken before that reading
// again starts: the first reading of the detail completed from then on is the one that ends the
// test (design.md §3.9). It is a function to call outside render, as the ref it reads.
export function useTestConnection(
  organizationId: string,
  integrationId: string,
  client: ApiClient = apiClient,
) {
  const queryClient = useQueryClient();
  const running = useRef(false);
  const answeredAt = useRef<number | null>(null);
  const mutation = useMutation<ConnectionTestResult, Error, void>({
    mutationFn: () => testConnection(client, organizationId, integrationId),
    networkMode: "always",
    // It runs before the mutation takes its final state (query-core `Mutation.execute`): the time
    // is there when the result first shows, even with the reading again in the same render.
    onSettled: () => {
      answeredAt.current = Date.now();
      running.current = false;
      for (const queryKey of [
        orgQueryKey(organizationId, "integrations"),
        currentOrganizationQueryKey(organizationId),
      ]) {
        void queryClient.invalidateQueries({ queryKey });
      }
    },
  });
  const settledAt = useCallback(() => answeredAt.current, []);
  const start = () => {
    if (!running.current) {
      running.current = true;
      answeredAt.current = null;
      mutation.mutate();
    }
  };
  return { ...mutation, start, settledAt };
}

export type WebhookRouteKey = components["schemas"]["WebhookRouteKey"];

export async function regenerateWebhookKey(
  client: ApiClient,
  organizationId: string,
  integrationId: string,
): Promise<WebhookRouteKey> {
  const { data, response } = await client.POST("/api/integrations/{id}/webhook-key/regenerate/", {
    params: { header: organizationHeader(organizationId), path: { id: integrationId } },
  });
  if (typeof data?.webhook_route_key !== "string") {
    throw await apiErrorFromResponse(response);
  }
  return data;
}

// "Regenerar" the webhook routing key (RF-INT-14, RN-INT-27, design.md §6.1). Once per press, like
// the test. The new key goes into the cached detail at once (the old one stops working when the
// backend answers) and nowhere else: `gcTime: 0` and the `reset` drop it from the mutation cache.
// Whatever the answer, the company's integrations and its `allowed_actions` are read again. The
// outcome is returned to the caller, which keeps only what it shows.
//
// `doubtful`: without knowing if it was regenerated, the key of the cached detail may be the old
// one until that detail is read well, however many tries it takes.
export function useRegenerateWebhookKey(
  organizationId: string,
  integrationId: string,
  client: ApiClient = apiClient,
) {
  const queryClient = useQueryClient();
  const running = useRef(false);
  const detailKey = integrationQueryKey(organizationId, integrationId);
  // Only listens: reading the detail is the screen's.
  const { dataUpdatedAt } = useQuery({
    ...integrationQueryOptions(organizationId, integrationId, client),
    enabled: false,
  });
  const [unsureOf, setUnsureOf] = useState<number | null>(null);
  const mutation = useMutation<WebhookRouteKey, Error, void>({
    mutationFn: () => regenerateWebhookKey(client, organizationId, integrationId),
    networkMode: "always",
    gcTime: 0,
    onSuccess: ({ webhook_route_key }) => {
      queryClient.setQueryData<Integration>(detailKey, (shown) =>
        shown?.management === undefined
          ? shown
          : { ...shown, management: { ...shown.management, webhook_route_key } },
      );
    },
    onError: (error) => {
      if (isUncertain(error)) {
        setUnsureOf(queryClient.getQueryState(detailKey)?.dataUpdatedAt ?? null);
      }
    },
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
  const { mutateAsync, reset } = mutation;
  // Resolves with the failure, or `null` once regenerated; `undefined` when a press was ignored.
  const start = async (): Promise<Error | null | undefined> => {
    if (running.current) {
      return undefined;
    }
    running.current = true;
    try {
      await mutateAsync();
      return null;
    } catch (error) {
      return error instanceof Error ? error : new Error("regenerate failed");
    } finally {
      reset();
    }
  };
  return { pending: mutation.isPending, doubtful: unsureOf === dataUpdatedAt, start };
}
