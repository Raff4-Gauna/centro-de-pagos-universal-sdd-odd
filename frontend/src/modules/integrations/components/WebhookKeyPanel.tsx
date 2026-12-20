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

import { type ApiError } from "@/lib/problem";

import { useRegenerateWebhookKey } from "../hooks/useIntegration";
import { isUncertain } from "../lib/create-integration-refusal";

// The webhook routing key of the integration (RF-INT-14, RN-INT-27, AC-INT-41, design.md §3.9,
// §6.1). Only the owner's and admin's detail brings it (`management.webhook_route_key`); it is
// not a credential, but it is shown only here: never in a log, the URL or storage. "Copiar" writes
// it to the clipboard (if the browser refuses, the field is selectable). "Regenerar" exists only
// with `integration.regenerate_webhook_key` in the integration's `allowed_actions`, and asks
// first: the current key stops working at once. Only the key is shown, never a URL (Q-448 a): the
// one in the provider's panel carries it and has to be updated with the new one. Nothing raw from
// the backend.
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
    "El identificador actual deja de funcionar en el momento: el proveedor no va a poder avisar de los cobros hasta que actualices, en su panel, la URL de notificaciones con el identificador nuevo.",
  cancel: "Cancelar",
  confirm: "Regenerar identificador",
  regenerated:
    "Identificador regenerado. Actualizá con él la URL de notificaciones en el panel del proveedor.",
  doubtful:
    "No pudimos saber si el identificador se regeneró: el que se ve puede estar viejo. No lo uses hasta que los datos de la integración se vuelvan a cargar.",
  errors: {
    forbidden: "No tenés permiso para regenerar el identificador.",
    organization_suspended: "La empresa está suspendida: no se puede regenerar el identificador.",
    not_found: "La integración ya no existe.",
    uncertain:
      "No pudimos saber si se regeneró. El identificador que se ve puede estar viejo: no lo uses todavía. Cerrá esta ventana y recargá la página para ver el vigente.",
  },
} as const;

const TEXTS = WEBHOOK_KEY_TEXTS;
const KNOWN_ERRORS: Readonly<Record<string, string>> = {
  forbidden: TEXTS.errors.forbidden,
  organization_suspended: TEXTS.errors.organization_suspended,
  not_found: TEXTS.errors.not_found,
};

type Failure = Readonly<{ severity: "warning" | "error"; text: string }>;

// Without an answer, or with a 5xx other than `organization_busy`, the key may have changed: a
// warning, not a failure.
function failureOf(error: unknown): Failure {
  if (isUncertain(error)) {
    return { severity: "warning", text: TEXTS.errors.uncertain };
  }
  const { code, title } = error as ApiError;
  return {
    severity: "error",
    text: Object.hasOwn(KNOWN_ERRORS, code) ? KNOWN_ERRORS[code]! : title,
  };
}

// The key that "Copiar" was pressed for: what it says is about that one, not the one shown later.
type Copy = Readonly<{ key: string; result: "copied" | "failed" }>;

function RegenerateDialog({
  pending,
  error,
  onCancel,
  onConfirm,
}: Readonly<{
  pending: boolean;
  error: Failure | null;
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
        {error === null ? null : <Alert severity={error.severity}>{error.text}</Alert>}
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
  const [copy, setCopy] = useState<Copy | null>(null);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<Failure | null>(null);
  const [regenerated, setRegenerated] = useState(false);
  const copyResult = copy?.key === webhookKey ? copy.result : null;

  async function copyKey() {
    try {
      await navigator.clipboard.writeText(webhookKey);
      setCopy({ key: webhookKey, result: "copied" });
    } catch {
      // No clipboard (an insecure context) or the browser refused: copying by hand still works.
      setCopy({ key: webhookKey, result: "failed" });
    }
  }

  function ask() {
    setError(null);
    setCopy(null);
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
      setRegenerated(true);
    } else {
      setError(failureOf(failure));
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
      {regeneration.doubtful ? <Alert severity="warning">{TEXTS.doubtful}</Alert> : null}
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
      {copyResult === "copied" ? (
        <Alert severity="success" role="status">
          {TEXTS.copied}
        </Alert>
      ) : null}
      {copyResult === "failed" ? <Alert severity="error">{TEXTS.copyFailed}</Alert> : null}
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
