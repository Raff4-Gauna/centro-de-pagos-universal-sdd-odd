"use client";

import ContentCopy from "@mui/icons-material/ContentCopy";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useId, useState } from "react";

import { ApiError } from "@/lib/problem";

import { useRegenerateWebhookKey } from "../hooks/useIntegration";

// The webhook routing key of the integration (RF-INT-14, RN-INT-27, AC-INT-41, design.md §3.9,
// §6.1). Only the owner's and admin's detail brings it (`management.webhook_route_key`); it is
// not a credential, but it is shown only here: never in a log, the URL or storage. "Copiar" writes
// it to the clipboard (if the browser refuses, the field is selectable). "Regenerar" exists only
// with `integration.regenerate_webhook_key` in the integration's `allowed_actions`, and asks
// first: the current key stops working at once. The full URL to paste depends on the webhooks
// route of SPEC-07, still undefined, so only the key is shown. Nothing raw from the backend.
export const WEBHOOK_KEY_TEXTS = {
  title: "Identificador de webhooks",
  description:
    "El proveedor lo usa para avisar de los cobros de esta integración. Va en la URL de notificaciones que se carga en su panel.",
  field: "Identificador",
  copy: "Copiar",
  copied: "Identificador copiado.",
  copyFailed: "No se pudo copiar: seleccioná el identificador y copialo a mano.",
  regenerate: "Regenerar",
  confirmTitle: "¿Regenerar el identificador de webhooks?",
  confirmBody:
    "El identificador actual deja de funcionar en el momento: el proveedor no va a poder avisar de los cobros hasta que pegues la URL nueva en su panel.",
  cancel: "Cancelar",
  confirm: "Regenerar identificador",
  regenerated: "Identificador regenerado. Pegá la URL nueva en el panel del proveedor.",
  errors: {
    forbidden: "No tenés permiso para regenerar el identificador.",
    organization_suspended: "La empresa está suspendida: no se puede regenerar el identificador.",
    not_found: "La integración ya no existe.",
    uncertain:
      "No pudimos saber si se regeneró. Revisá el identificador que muestra la integración antes de pegarlo.",
  },
} as const;

const TEXTS = WEBHOOK_KEY_TEXTS;
const KNOWN_ERRORS: Readonly<Record<string, string>> = {
  forbidden: TEXTS.errors.forbidden,
  organization_suspended: TEXTS.errors.organization_suspended,
  not_found: TEXTS.errors.not_found,
};

// Without an answer, or with a 5xx other than `organization_busy`, the key may have changed.
export function regenerateErrorText(error: unknown): string {
  if (
    !(error instanceof ApiError) ||
    (error.code !== "organization_busy" && (error.status < 400 || error.status >= 500))
  ) {
    return TEXTS.errors.uncertain;
  }
  return Object.hasOwn(KNOWN_ERRORS, error.code) ? KNOWN_ERRORS[error.code]! : error.title;
}

type CopyState = "idle" | "copied" | "failed";

function RegenerateDialog({
  pending,
  error,
  onCancel,
  onConfirm,
}: Readonly<{
  pending: boolean;
  error: string | null;
  onCancel: () => void;
  onConfirm: () => void;
}>) {
  const titleId = useId();
  const bodyId = useId();
  return (
    <Dialog
      open
      onClose={pending ? undefined : onCancel}
      aria-labelledby={titleId}
      aria-describedby={bodyId}
      fullWidth
      maxWidth="sm"
    >
      <DialogTitle id={titleId}>{TEXTS.confirmTitle}</DialogTitle>
      <DialogContent className="tw-flex tw-flex-col tw-gap-4">
        <DialogContentText id={bodyId}>{TEXTS.confirmBody}</DialogContentText>
        {error === null ? null : <Alert severity="error">{error}</Alert>}
      </DialogContent>
      <DialogActions>
        <Button onClick={onCancel} disabled={pending}>
          {TEXTS.cancel}
        </Button>
        <Button variant="contained" color="warning" loading={pending} onClick={onConfirm}>
          {TEXTS.confirm}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

export type WebhookKeyPanelProps = Readonly<{
  organizationId: string;
  integrationId: string;
  webhookKey: string;
  // `integration.regenerate_webhook_key` is in the integration's `allowed_actions`.
  canRegenerate: boolean;
}>;

export function WebhookKeyPanel({
  organizationId,
  integrationId,
  webhookKey,
  canRegenerate,
}: WebhookKeyPanelProps) {
  const titleId = useId();
  const regeneration = useRegenerateWebhookKey(organizationId, integrationId);
  const [copy, setCopy] = useState<CopyState>("idle");
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [regenerated, setRegenerated] = useState(false);

  async function copyKey() {
    try {
      await navigator.clipboard.writeText(webhookKey);
      setCopy("copied");
    } catch {
      // No clipboard (an insecure context) or the browser refused: copying by hand still works.
      setCopy("failed");
    }
  }

  function ask() {
    setError(null);
    setRegenerated(false);
    setAsking(true);
  }

  async function confirm() {
    const failure = await regeneration.start();
    if (failure === undefined) {
      return;
    }
    if (failure === null) {
      setAsking(false);
      setCopy("idle");
      setRegenerated(true);
    } else {
      setError(regenerateErrorText(failure));
    }
  }

  return (
    <section aria-labelledby={titleId} className="tw-flex tw-flex-col tw-gap-3">
      <Typography id={titleId} component="h2" variant="h6">
        {TEXTS.title}
      </Typography>
      <Typography variant="body2" color="text.secondary">
        {TEXTS.description}
      </Typography>
      <TextField
        label={TEXTS.field}
        value={webhookKey}
        onFocus={(event) => event.target.select()}
        slotProps={{ htmlInput: { readOnly: true, spellCheck: false } }}
        fullWidth
      />
      <div className="tw-flex tw-flex-wrap tw-gap-2">
        <Button variant="outlined" startIcon={<ContentCopy />} onClick={() => void copyKey()}>
          {TEXTS.copy}
        </Button>
        {canRegenerate ? (
          <Button variant="outlined" color="warning" onClick={ask}>
            {TEXTS.regenerate}
          </Button>
        ) : null}
      </div>
      {copy === "copied" ? (
        <Alert severity="success" role="status">
          {TEXTS.copied}
        </Alert>
      ) : null}
      {copy === "failed" ? <Alert severity="error">{TEXTS.copyFailed}</Alert> : null}
      {regenerated ? <Alert severity="success">{TEXTS.regenerated}</Alert> : null}
      {asking ? (
        <RegenerateDialog
          pending={regeneration.pending}
          error={error}
          onCancel={() => setAsking(false)}
          onConfirm={() => void confirm()}
        />
      ) : null}
    </section>
  );
}
