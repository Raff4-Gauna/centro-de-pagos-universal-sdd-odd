"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";

import { apiClient, type ApiClient, organizationHeader, orgQueryKey } from "@/lib/api-client";
import { apiErrorFromResponse } from "@/lib/problem";
import { currentOrganizationQueryKey } from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";

import type { SchemaOutput } from "../lib/schema-to-zod";

// The actions on one integration (RF-INT-04, RF-INT-06, design.md §6.1): replacing its
// credentials, reactivating it (with a new set if it is disconnected), deactivating and
// disconnecting it. Only what the screen shows comes back: how the test on saving went, or that
// it was done. The rest of the answer is dropped and the integration is read again.
export type SavedCredentials = Readonly<{ connected: boolean; reason: string | null }>;
export type LifecycleAction = "deactivate" | "reactivate" | "disconnect";

type Target = Readonly<{ client: ApiClient; organizationId: string; integrationId: string }>;

function params({ organizationId, integrationId }: Target) {
  return { header: organizationHeader(organizationId), path: { id: integrationId } };
}

// A 2xx that does not say how the test went is an unexpected response, never "connected".
async function tested(
  data: { connection_test?: { result: string; reason: string | null } } | undefined,
  response: Response,
): Promise<SavedCredentials> {
  if (data?.connection_test === undefined) {
    throw await apiErrorFromResponse(response);
  }
  const { result, reason } = data.connection_test;
  return { connected: result === "connected", reason };
}

export async function replaceCredentials(
  target: Target,
  credentials: SchemaOutput,
): Promise<SavedCredentials> {
  const { data, response } = await target.client.PUT("/api/integrations/{id}/credentials/", {
    params: params(target),
    body: { credentials },
  });
  return tested(data, response);
}

export async function reactivateWithCredentials(
  target: Target,
  credentials: SchemaOutput,
): Promise<SavedCredentials> {
  const { data, response } = await target.client.POST("/api/integrations/{id}/reactivate/", {
    params: params(target),
    body: { credentials },
  });
  return tested(data, response);
}

// Without a body: an inactive one comes back with its credentials, and the other two never take one.
export async function changeLifecycle(target: Target, action: LifecycleAction): Promise<void> {
  const route = `/api/integrations/{id}/${action}/` as const;
  const { data, response } = await target.client.POST(route, { params: params(target) });
  // A 2xx without the integration is an unexpected response, never "done".
  if (data?.status === undefined) {
    throw await apiErrorFromResponse(response);
  }
}

export type Outcome<Result> =
  Readonly<{ ok: true; data: Result }> | Readonly<{ ok: false; error: unknown }>;

// One action, once per press: a second press before the first one is settled is ignored. Its
// variables may carry credentials (C-06), so nothing keeps them: `gcTime: 0` and the `reset()` when
// it settles take the mutation out of the cache, and the caller gets the outcome from `start`.
// `networkMode: "always"`: without network it fails at once; the default would pause it and send
// it by itself later. Whatever the answer, every list and detail of the company's integrations
// (Inicio's too) and its `allowed_actions` are read again, without waiting.
export function useIntegrationAction<Variables, Result>(
  organizationId: string,
  integrationId: string,
  run: (target: Target, variables: Variables) => Promise<Result>,
  client: ApiClient = apiClient,
) {
  const queryClient = useQueryClient();
  const running = useRef(false);
  const mutation = useMutation<Result, Error, Variables>({
    mutationFn: (variables) => run({ client, organizationId, integrationId }, variables),
    gcTime: 0,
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
  const { mutateAsync, reset } = mutation;
  // `undefined` when the press was ignored.
  const start = async (variables: Variables): Promise<Outcome<Result> | undefined> => {
    if (running.current) {
      return undefined;
    }
    running.current = true;
    try {
      return { ok: true, data: await mutateAsync(variables) };
    } catch (error) {
      return { ok: false, error };
    } finally {
      reset();
    }
  };
  return { pending: mutation.isPending, start };
}
