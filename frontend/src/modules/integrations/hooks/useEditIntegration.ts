"use client";

import { apiClient, type ApiClient, organizationHeader } from "@/lib/api-client";
import { apiErrorFromResponse } from "@/lib/problem";

import { UnreadError } from "../lib/edit-integration-errors";
import {
  type EditChanges,
  type Saved,
  savedOf,
  wouldOverwrite,
} from "../lib/edit-integration-form";
import { isUncertain } from "../lib/uncertain";
import { fetchIntegration, integrationQueryKey } from "./useIntegration";
import { useIntegrationAction } from "./useIntegrationLifecycle";

// Editing the name and the configuration of one integration (RF-INT-04, design.md §6.1). The
// contract has no version to send with the change, so the integration is read again right before:
// if what would be written over is no longer what the form started from, nothing is sent and the
// caller gets what is saved now. Only a change made between that reading and the writing escapes.
export type Edit = Readonly<{ base: Saved; changes: EditChanges }>;
// `now` is null when the changes were saved.
export type EditResult = Readonly<{ now: Saved | null }>;

type Target = Readonly<{ client: ApiClient; organizationId: string; integrationId: string }>;

async function savedNow({ client, organizationId, integrationId }: Target): Promise<Saved> {
  let saved: Saved | null;
  try {
    const key = integrationQueryKey(organizationId, integrationId);
    saved = savedOf(await fetchIntegration(client, key));
  } catch (error) {
    // This one wrote nothing, so it is never an uncertain result.
    throw isUncertain(error) ? new UnreadError() : error;
  }
  if (saved === null) {
    throw new UnreadError();
  }
  return saved;
}

export async function editIntegration(
  target: Target,
  { base, changes }: Edit,
): Promise<EditResult> {
  const now = await savedNow(target);
  if (wouldOverwrite(base, now, changes)) {
    return { now };
  }
  const { data, response } = await target.client.PATCH("/api/integrations/{id}/", {
    params: {
      header: organizationHeader(target.organizationId),
      path: { id: target.integrationId },
    },
    body: changes,
  });
  // A 2xx without the integration is an unexpected response, never "saved".
  if (data?.id === undefined) {
    throw await apiErrorFromResponse(response);
  }
  return { now: null };
}

export function useEditIntegration(
  organizationId: string,
  integrationId: string,
  client: ApiClient = apiClient,
) {
  return useIntegrationAction(organizationId, integrationId, editIntegration, client);
}
