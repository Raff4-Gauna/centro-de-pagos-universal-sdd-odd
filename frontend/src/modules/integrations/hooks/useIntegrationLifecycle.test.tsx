import { onlineManager, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useIntegrationAction } from "./useIntegrationLifecycle";

// Every action on an integration goes through this hook (RF-INT-04, RF-INT-06).
afterEach(() => onlineManager.setOnline(true));

describe("useIntegrationAction (RF-INT-04, RF-INT-06)", () => {
  it("test_RF_INT_04_without_network_it_fails_at_once_and_is_not_sent_later", async () => {
    onlineManager.setOnline(false);
    const client = new QueryClient();
    const run = vi.fn(() => Promise.reject(new TypeError("no network")));
    const { result } = renderHook(
      () => useIntegrationAction(crypto.randomUUID(), crypto.randomUUID(), run),
      {
        wrapper: ({ children }: { children: ReactNode }) => (
          <QueryClientProvider client={client}>{children}</QueryClientProvider>
        ),
      },
    );
    let outcome: unknown;
    act(() => void result.current.start(undefined).then((settled) => (outcome = settled)));
    await vi.waitFor(() => expect(outcome).toMatchObject({ ok: false }));
    await act(async () => onlineManager.setOnline(true));
    expect(run).toHaveBeenCalledTimes(1);
  });
});
