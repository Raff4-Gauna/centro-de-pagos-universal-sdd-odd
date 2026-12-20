"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Typography from "@mui/material/Typography";
import { useEffect, useId, useRef, useState } from "react";

import type { Integration } from "../hooks/useIntegrations";
import {
  changeLifecycle,
  type LifecycleAction,
  useIntegrationAction,
} from "../hooks/useIntegrationLifecycle";
import { type ActionRefusal, actionRefusalOf } from "../lib/integration-action-errors";

// "Desactivar", "Reactivar" (an inactive one, which comes back with its credentials) and
// "Desconectar" (RF-INT-06, RN-INT-14, RN-INT-18, RN-INT-24, design.md §3.9, §4.5, §6.1), each
// after a confirmation that says what it does. A button shows only with its action in the
// integration's `allowed_actions`; a disconnected one is reactivated with new credentials
// (CredentialsDialog). "Desconectar" is disabled, with the reason beside it, while
// `management.disconnect_blocked_reason` says there are pending charges; the backend decides
// again when it is pressed. A dialog cannot be closed while its request is out. Nothing is said
// done until the backend's `200`; refusals: lib/integration-action-errors.ts.
export const LIFECYCLE_TEXTS = {
  deactivate: "Desactivar",
  reactivate: "Reactivar",
  disconnect: "Desconectar",
  deactivateTitle: "¿Desactivar la integración?",
  deactivateBody:
    "Deja de admitir cobros nuevos. Conserva sus credenciales, la cuenta, los vínculos y las cajas, y se puede reactivar cuando quieras.",
  reactivateTitle: "¿Reactivar la integración?",
  reactivateBody:
    "Vuelve a estar activa con las credenciales que tenía guardadas. Que admita cobros depende también de su conexión y de su cuenta.",
  disconnectTitle: "¿Desconectar la integración?",
  disconnectBody:
    "Se borran sus credenciales y deja de admitir cobros. Conserva la cuenta, los vínculos, las cajas y el historial. Para volver a usarla hay que reactivarla cargando credenciales nuevas de la misma cuenta.",
  pendingCharges: "No se puede desconectar mientras tenga cobros pendientes.",
  cancel: "Cancelar",
  close: "Cerrar",
  confirm: "Confirmar",
  deactivated: "Integración desactivada.",
  reactivated: "Integración reactivada.",
  disconnected: "Integración desconectada: se borraron sus credenciales.",
} as const;

const TEXTS = LIFECYCLE_TEXTS;

type Shown = Readonly<{ action: LifecycleAction; title: string; body: string; done: string }>;

const ACTIONS: Readonly<Record<LifecycleAction, Shown & { label: string }>> = {
  deactivate: {
    action: "deactivate",
    label: TEXTS.deactivate,
    title: TEXTS.deactivateTitle,
    body: TEXTS.deactivateBody,
    done: TEXTS.deactivated,
  },
  reactivate: {
    action: "reactivate",
    label: TEXTS.reactivate,
    title: TEXTS.reactivateTitle,
    body: TEXTS.reactivateBody,
    done: TEXTS.reactivated,
  },
  disconnect: {
    action: "disconnect",
    label: TEXTS.disconnect,
    title: TEXTS.disconnectTitle,
    body: TEXTS.disconnectBody,
    done: TEXTS.disconnected,
  },
};

type ConfirmProps = Readonly<{
  organizationId: string;
  integrationId: string;
  shown: Shown;
  onClose: () => void;
  onDone: () => void;
}>;

function ConfirmDialog({ organizationId, integrationId, shown, onClose, onDone }: ConfirmProps) {
  const titleId = useId();
  const bodyId = useId();
  const alertRef = useRef<HTMLDivElement>(null);
  const run = useIntegrationAction(organizationId, integrationId, changeLifecycle);
  const [refusal, setRefusal] = useState<ActionRefusal | null>(null);
  const [uncertainSeen, setUncertainSeen] = useState(false);
  const final = refusal?.final === true;

  useEffect(() => {
    if (refusal !== null) {
      alertRef.current?.focus();
    }
  }, [refusal]);

  async function confirm() {
    const outcome = await run.start(shown.action);
    if (outcome === undefined) {
      return;
    }
    if (outcome.ok) {
      onDone();
      return;
    }
    const refused = actionRefusalOf(outcome.error, "lifecycle", {
      afterUncertain: uncertainSeen,
    });
    if (refused.uncertain) {
      setUncertainSeen(true);
    }
    setRefusal(refused);
  }

  return (
    <Dialog
      open
      onClose={run.pending ? undefined : onClose}
      aria-labelledby={titleId}
      aria-describedby={bodyId}
      fullWidth
      maxWidth="sm"
    >
      <DialogTitle id={titleId}>{shown.title}</DialogTitle>
      <DialogContent className="tw-flex tw-flex-col tw-gap-4">
        <DialogContentText id={bodyId}>{shown.body}</DialogContentText>
        {refusal === null ? null : (
          <Alert ref={alertRef} severity={refusal.uncertain ? "warning" : "error"} tabIndex={-1}>
            {refusal.message}
          </Alert>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={run.pending}>
          {final ? TEXTS.close : TEXTS.cancel}
        </Button>
        {final ? null : (
          <Button
            variant="contained"
            color={shown.action === "reactivate" ? "primary" : "warning"}
            loading={run.pending}
            onClick={() => void confirm()}
          >
            {TEXTS.confirm}
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}

export type IntegrationLifecycleActionsProps = Readonly<{
  organizationId: string;
  integration: Integration;
}>;

export function IntegrationLifecycleActions({
  organizationId,
  integration,
}: IntegrationLifecycleActionsProps) {
  const reasonId = useId();
  const alertRef = useRef<HTMLDivElement>(null);
  const [asking, setAsking] = useState<Shown | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const allowed = new Set(integration.allowed_actions);
  const blocked = integration.management?.disconnect_blocked_reason === "pending_charges";
  // A disconnected one comes back with new credentials: CredentialsDialog offers it.
  const offered = (["deactivate", "reactivate", "disconnect"] as const).filter(
    (action) =>
      allowed.has(`integration.${action}`) &&
      !(action === "reactivate" && integration.status === "disconnected"),
  );

  useEffect(() => {
    if (done !== null) {
      alertRef.current?.focus();
    }
  }, [done]);

  return (
    <>
      {offered.map((action) => {
        const isBlocked = action === "disconnect" && blocked;
        return (
          <Button
            key={action}
            variant="outlined"
            color={action === "reactivate" ? "primary" : "warning"}
            disabled={isBlocked}
            aria-describedby={isBlocked ? reasonId : undefined}
            onClick={() => {
              setDone(null);
              setAsking(ACTIONS[action]);
            }}
          >
            {ACTIONS[action].label}
          </Button>
        );
      })}
      {offered.includes("disconnect") && blocked ? (
        <Typography id={reasonId} variant="body2" color="text.secondary" className="tw-w-full">
          {TEXTS.pendingCharges}
        </Typography>
      ) : null}
      {done === null ? null : (
        <Alert ref={alertRef} severity="success" tabIndex={-1} className="tw-w-full">
          {done}
        </Alert>
      )}
      {asking === null ? null : (
        <ConfirmDialog
          organizationId={organizationId}
          integrationId={integration.id}
          shown={asking}
          onClose={() => setAsking(null)}
          onDone={() => {
            setAsking(null);
            setDone(asking.done);
          }}
        />
      )}
    </>
  );
}
