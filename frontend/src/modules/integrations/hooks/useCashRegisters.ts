"use client";

import { queryOptions, useQuery } from "@tanstack/react-query";

import {
  apiClient,
  type ApiClient,
  organizationHeader,
  orgHeaderFromKey,
  orgQueryKey,
} from "@/lib/api-client";
import { apiErrorFromResponse, type ApiError } from "@/lib/problem";
import type { components } from "@/types/api";

import { INTEGRATIONS_PAGE_SIZE } from "./useIntegrations";

// The cash registers of a branch (RF-INT-09, RN-INT-12, design.md §3.9, §6.1), active or not: list,
// create, rename, deactivate and reactivate. One list for the branch, which each of its links
// filters. The key is under `['org', orgId, 'integrations', …]`, so whatever reads the
// integrations or the links again reads them too: `is_usable` depends on those. The writes run in
// `useBranchLinkAction` (once per press, never paused, nothing kept).
export type CashRegister = components["schemas"]["CashRegister"];
export type RegisterMode = components["schemas"]["CashRegisterModeEnum"];
export type CashRegisterAction = "deactivate" | "reactivate";
export type NewCashRegister = Omit<
  components["schemas"]["CashRegisterCreateRequest"],
  "integration_id"
>;

export function cashRegistersQueryKey(organizationId: string, branchId: string) {
  return orgQueryKey(organizationId, "integrations", "cash-registers", branchId);
}

type CashRegistersQueryKey = ReturnType<typeof cashRegistersQueryKey>;

export async function fetchCashRegisters(
  client: ApiClient,
  queryKey: CashRegistersQueryKey,
  signal?: AbortSignal,
): Promise<CashRegister[]> {
  const registers: CashRegister[] = [];
  for (let page = 1; ; page += 1) {
    const { data, response } = await client.GET("/api/cash-registers/", {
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
    registers.push(...data.results);
    // `count` bounds the loop too: a `next` that never ends cannot keep the tab reading.
    if (!data.next || data.results.length === 0 || registers.length >= data.count) {
      return registers;
    }
  }
}

export function cashRegistersQueryOptions(
  organizationId: string,
  branchId: string,
  client: ApiClient = apiClient,
) {
  return queryOptions<CashRegister[], ApiError, CashRegister[], CashRegistersQueryKey>({
    queryKey: cashRegistersQueryKey(organizationId, branchId),
    queryFn: ({ queryKey, signal }) => fetchCashRegisters(client, queryKey, signal),
  });
}

export function useCashRegisters(organizationId: string, branchId: string) {
  return useQuery(cashRegistersQueryOptions(organizationId, branchId));
}

type Target = Readonly<{ client: ApiClient; organizationId: string; integrationId: string }>;

// A 2xx without the register is an unexpected response, never "done".
async function requireRegister(data: CashRegister | undefined, response: Response): Promise<void> {
  if (data?.id === undefined) {
    throw await apiErrorFromResponse(response);
  }
}

export async function createCashRegister(
  { client, organizationId, integrationId }: Target,
  register: NewCashRegister,
): Promise<void> {
  const { data, response } = await client.POST("/api/cash-registers/", {
    params: { header: organizationHeader(organizationId) },
    body: { ...register, integration_id: integrationId },
  });
  await requireRegister(data, response);
}

export async function renameCashRegister(
  { client, organizationId }: Target,
  { registerId, name }: Readonly<{ registerId: string; name: string }>,
): Promise<void> {
  const { data, response } = await client.PATCH("/api/cash-registers/{id}/", {
    params: { header: organizationHeader(organizationId), path: { id: registerId } },
    body: { name },
  });
  await requireRegister(data, response);
}

export async function changeCashRegister(
  { client, organizationId }: Target,
  { registerId, action }: Readonly<{ registerId: string; action: CashRegisterAction }>,
): Promise<void> {
  const route = `/api/cash-registers/{id}/${action}/` as const;
  const { data, response } = await client.POST(route, {
    params: { header: organizationHeader(organizationId), path: { id: registerId } },
  });
  await requireRegister(data, response);
}
