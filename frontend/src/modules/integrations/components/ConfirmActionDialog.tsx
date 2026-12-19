"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import { useEffect, useId, useRef, useState } from "react";

import type { Outcome } from "../hooks/useIntegrationLifecycle";
import type { ActionRefusal } from "../lib/integration-action-errors";

// A confirmation that says what an action does and then does it. It stays open until the backend
// answers: it cannot be closed while the request is out, closes only when it is done, and a refusal
// stays in it (`final`: only closing is left; "uncertain": neither done nor failed, and the next
// refusal is told so).
export const CONFIRM_TEXTS = {
  cancel: "Cancelar",
  close: "Cerrar",
  confirm: "Confirmar",
} as const;

const TEXTS = CONFIRM_TEXTS;

export type ConfirmActionDialogProps = Readonly<{
  title: string;
  body: string;
  color: "primary" | "warning";
  pending: boolean;
  // `undefined`: the press was ignored.
  run: () => Promise<Outcome<void> | undefined>;
  refusalOf: (error: unknown, afterUncertain: boolean) => ActionRefusal;
  onClose: () => void;
  onDone: () => void;
}>;

export function ConfirmActionDialog({
  title,
  body,
  color,
  pending,
  run,
  refusalOf,
  onClose,
  onDone,
}: ConfirmActionDialogProps) {
  const titleId = useId();
  const bodyId = useId();
  const alertRef = useRef<HTMLDivElement>(null);
  const [refusal, setRefusal] = useState<ActionRefusal | null>(null);
  const [uncertainSeen, setUncertainSeen] = useState(false);
  const final = refusal?.final === true;

  useEffect(() => {
    if (refusal !== null) {
      alertRef.current?.focus();
    }
  }, [refusal]);

  async function confirm() {
    const outcome = await run();
    if (outcome === undefined) {
      return;
    }
    if (outcome.ok) {
      onDone();
      return;
    }
    const refused = refusalOf(outcome.error, uncertainSeen);
    if (refused.uncertain) {
      setUncertainSeen(true);
    }
    setRefusal(refused);
  }

  return (
    <Dialog
      open
      onClose={pending ? undefined : onClose}
      aria-labelledby={titleId}
      aria-describedby={bodyId}
      fullWidth
      maxWidth="sm"
    >
      <DialogTitle id={titleId}>{title}</DialogTitle>
      <DialogContent className="tw-flex tw-flex-col tw-gap-4">
        <DialogContentText id={bodyId}>{body}</DialogContentText>
        {refusal === null ? null : (
          <Alert ref={alertRef} severity={refusal.uncertain ? "warning" : "error"} tabIndex={-1}>
            {refusal.message}
          </Alert>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={pending}>
          {final ? TEXTS.close : TEXTS.cancel}
        </Button>
        {final ? null : (
          <Button
            variant="contained"
            color={color}
            loading={pending}
            onClick={() => void confirm()}
          >
            {TEXTS.confirm}
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}
