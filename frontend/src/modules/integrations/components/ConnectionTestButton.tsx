"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useRef } from "react";

import { ApiError } from "@/lib/problem";

import { useTestConnection } from "../hooks/useIntegration";
import { connectionReasonText, testErrorText } from "../lib/connection-messages";
import { isUncertain } from "../lib/uncertain";

// "Probar conexión" (RF-INT-05, RN-INT-10, design.md §3.9, §4.4): a `LoadingButton` and the result
// in an `Alert`, with the text of lib/connection-messages.ts, never the `reason` nor the body of
// the answer. The button exists only with `integration.test_connection` in the integration's
// `allowed_actions`; the result stays after it goes away (a suspension reported by the test
// itself). When the answer arrives the focus goes to the result only if nothing has it: a browser
// takes it from the disabled button, and a person who went elsewhere keeps it. The result goes
// away when `resultKey` changes (another action finished) and no test is running, and the notice
// of a `429` when its `Retry-After` ends; if it had the focus, the button takes it.
export const CONNECTION_TEST_TEXTS = {
  test: "Probar conexión",
  testing: "Probando la conexión con el proveedor. Puede tardar unos segundos.",
  connected: "La conexión funciona: el proveedor aceptó las credenciales.",
  unverified: "La prueba no dejó un resultado. Probá de nuevo.",
} as const;

const TEXTS = CONNECTION_TEST_TEXTS;

// The longest delay `setTimeout` takes: a browser runs a longer one at once.
const LONGEST_TIMEOUT = 2_147_483_647;

type Shown = Readonly<{ severity: "success" | "warning" | "error"; text: string }>;

function shownOf(test: ReturnType<typeof useTestConnection>): Shown | null {
  if (test.isError) {
    // Without an answer the test may have worked: unknown, not failed.
    const severity = isUncertain(test.error) ? "warning" : "error";
    return { severity, text: testErrorText(test.error) };
  }
  if (!test.isSuccess) {
    return null;
  }
  const { connection_status: status, connection_reason: reason } = test.data;
  if (status === "connected") {
    return { severity: "success", text: TEXTS.connected };
  }
  if (status === "credentials_invalid") {
    return { severity: "error", text: connectionReasonText(reason) };
  }
  return status === "connection_error"
    ? { severity: "warning", text: connectionReasonText(reason) }
    : { severity: "warning", text: TEXTS.unverified };
}

// Milliseconds until a `429` stops being true, or null: without `Retry-After`, or with a wait no
// timer takes, its notice stays until another action or the next test.
function waitOf(error: Error | null): number | null {
  if (!(error instanceof ApiError) || error.status !== 429 || error.retryAfter === null) {
    return null;
  }
  const wait = error.retryAfter * 1000;
  return wait > LONGEST_TIMEOUT ? null : wait;
}

export type ConnectionTestButtonProps = Readonly<{
  organizationId: string;
  integrationId: string;
  // `integration.test_connection` is in the integration's `allowed_actions`.
  allowed: boolean;
  // Changes only when another action changed the integration (IntegrationDetailScreen.tsx).
  resultKey: string;
}>;

export function ConnectionTestButton({
  organizationId,
  integrationId,
  allowed,
  resultKey,
}: ConnectionTestButtonProps) {
  const test = useTestConnection(organizationId, integrationId);
  const alertRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const seenKey = useRef(resultKey);
  const waitTimer = useRef<number | undefined>(undefined);
  const shown = shownOf(test);
  const settled = test.isSuccess || test.isError;
  const wait = waitOf(test.error);
  const { reset } = test;

  // Takes the result away; the focus it had goes to the button, if there is one.
  const clear = useCallback(() => {
    window.clearTimeout(waitTimer.current);
    const focused = alertRef.current?.contains(document.activeElement) ?? false;
    reset();
    if (focused) {
      buttonRef.current?.focus();
    }
  }, [reset]);

  useEffect(() => {
    if (settled && document.activeElement === document.body) {
      alertRef.current?.focus();
    }
  }, [settled, test.submittedAt]);

  // A running test is not cut short: a key that changes meanwhile counts as seen, and the result
  // shows when it arrives.
  useEffect(() => {
    if (seenKey.current === resultKey) {
      return;
    }
    seenKey.current = resultKey;
    if (settled) {
      clear();
    }
  }, [resultKey, settled, clear]);

  useEffect(() => {
    if (wait === null) {
      return undefined;
    }
    const timer = window.setTimeout(clear, wait);
    waitTimer.current = timer;
    return () => window.clearTimeout(timer);
  }, [wait, test.error, clear]);

  // A press cancels the end of the previous wait at once, not when the press is rendered: a wait
  // ending in between would reset the test that just started and hide its result.
  const submit = () => {
    window.clearTimeout(waitTimer.current);
    test.start();
  };

  return (
    <div className="tw-flex tw-flex-col tw-items-start tw-gap-2">
      {allowed ? (
        <Button ref={buttonRef} variant="outlined" loading={test.isPending} onClick={submit}>
          {TEXTS.test}
        </Button>
      ) : null}
      <Typography role="status" variant="body2" color="text.secondary">
        {test.isPending ? TEXTS.testing : null}
      </Typography>
      {shown === null || test.isPending ? null : (
        <Alert ref={alertRef} severity={shown.severity} tabIndex={-1} className="tw-w-full">
          {shown.text}
        </Alert>
      )}
    </div>
  );
}
