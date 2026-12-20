"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useEffect, useRef } from "react";

import { useTestConnection } from "../hooks/useIntegration";
import { connectionReasonText, testErrorText } from "../lib/connection-messages";
import { isUncertain } from "../lib/create-integration-refusal";

// "Probar conexión" (RF-INT-05, RN-INT-10, design.md §3.9, §4.4): a `LoadingButton` and the result
// in an `Alert`, with the text of lib/connection-messages.ts, never the `reason` nor the body of
// the answer. The button exists only with `integration.test_connection` in the integration's
// `allowed_actions`; the result stays after it goes away (a suspension reported by the test
// itself). When the answer arrives the focus goes to the result only if nothing has it: a browser
// takes it from the disabled button, and a person who went elsewhere keeps it.
export const CONNECTION_TEST_TEXTS = {
  test: "Probar conexión",
  testing: "Probando la conexión con el proveedor. Puede tardar unos segundos.",
  connected: "La conexión funciona: el proveedor aceptó las credenciales.",
  unverified: "La prueba no dejó un resultado. Probá de nuevo.",
} as const;

const TEXTS = CONNECTION_TEST_TEXTS;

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

export type ConnectionTestButtonProps = Readonly<{
  organizationId: string;
  integrationId: string;
  // `integration.test_connection` is in the integration's `allowed_actions`.
  allowed: boolean;
}>;

export function ConnectionTestButton({
  organizationId,
  integrationId,
  allowed,
}: ConnectionTestButtonProps) {
  const test = useTestConnection(organizationId, integrationId);
  const alertRef = useRef<HTMLDivElement>(null);
  const shown = shownOf(test);
  const settled = test.isSuccess || test.isError;

  useEffect(() => {
    if (settled && document.activeElement === document.body) {
      alertRef.current?.focus();
    }
  }, [settled, test.submittedAt]);

  return (
    <div className="tw-flex tw-flex-col tw-items-start tw-gap-2">
      {allowed ? (
        <Button variant="outlined" loading={test.isPending} onClick={test.start}>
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
