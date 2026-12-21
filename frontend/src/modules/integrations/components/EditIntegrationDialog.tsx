"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Typography from "@mui/material/Typography";
import { useEffect, useId, useRef, useState } from "react";

import { ErrorNotice } from "@/components/ErrorNotice";

import { useEditIntegration } from "../hooks/useEditIntegration";
import type { Integration } from "../hooks/useIntegrations";
import { useProviderCatalog } from "../hooks/useProviderCatalog";
import { type Saved, savedOf } from "../lib/edit-integration-form";
import type { FieldSpec } from "../lib/schema-to-zod";
import { EDIT_TEXTS as TEXTS, EditIntegrationForm } from "./EditIntegrationForm";

// "Editar" in the detail of an integration (RF-INT-04, RN-INT-08, Q-450 a), design.md §3.9, §6.1):
// its name and its configuration, starting with what is saved. The button shows only with
// `integration.update` in the integration's `allowed_actions`. No credential is shown or asked for:
// they have their own dialog (CredentialsDialog). The fields come from the provider's schema, in
// the catalog. Without the provider only the name can be changed (the backend has no schema to
// check the rest), and the same if the schema marks a field of the configuration as secret: its
// value is never known here, and sending the configuration without it would erase it.
//
// The catalog is read again on opening: with an old schema, saved data would look like data the
// provider no longer asks for. The form (EditIntegrationForm.tsx) starts when that reading arrives
// and stays. It cannot be closed while it saves.
const UPDATE_ACTION = "integration.update";

// What of the configuration can be edited, and why not when it cannot.
function editable(specs: readonly FieldSpec[] | undefined) {
  if (specs === undefined) {
    return { specs: [], hint: TEXTS.providerGone };
  }
  return specs.some(({ secret }) => secret)
    ? { specs: [], hint: TEXTS.secretConfiguration }
    : { specs, hint: null };
}

type EditIntegrationDialogProps = Readonly<{
  organizationId: string;
  integration: Integration;
  saved: Saved;
  onClose: () => void;
  onSaved: () => void;
}>;

export function EditIntegrationDialog({
  organizationId,
  integration,
  saved,
  onClose,
  onSaved,
}: EditIntegrationDialogProps) {
  const titleId = useId();
  const catalog = useProviderCatalog(organizationId, { fresh: true });
  const action = useEditIntegration(organizationId, integration.id);

  // Once drawn, the form stays even if the catalog is read again and fails.
  const [ready, setReady] = useState(false);
  if (!ready && catalog.isSuccess && catalog.isFetchedAfterMount) {
    setReady(true);
  }

  function body() {
    if (ready && catalog.data !== undefined) {
      const provider = catalog.data.find(
        ({ provider_code: code }) => code === integration.provider_code,
      );
      return (
        <EditIntegrationForm
          saved={saved}
          {...editable(provider?.fields.configuration)}
          action={action}
          onClose={onClose}
          onSaved={onSaved}
        />
      );
    }
    return (
      <>
        <DialogContent>
          {catalog.isError ? (
            <ErrorNotice
              message={catalog.error.title}
              onRetry={() => void catalog.refetch()}
              retrying={catalog.isFetching}
            />
          ) : (
            <Typography role="status" aria-busy="true">
              {TEXTS.loadingFields}
            </Typography>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>{TEXTS.close}</Button>
        </DialogActions>
      </>
    );
  }

  return (
    <Dialog
      open
      fullWidth
      maxWidth="sm"
      onClose={action.pending ? undefined : onClose}
      aria-labelledby={titleId}
    >
      <DialogTitle id={titleId}>{TEXTS.title}</DialogTitle>
      {body()}
    </Dialog>
  );
}

// The button the detail shows, its dialog and the notice that it was saved.
export function EditIntegrationAction({
  organizationId,
  integration,
}: Readonly<{ organizationId: string; integration: Integration }>) {
  const alertRef = useRef<HTMLDivElement>(null);
  const [opened, setOpened] = useState(false);
  const [done, setDone] = useState(false);
  const saved = savedOf(integration);

  useEffect(() => {
    if (done) {
      alertRef.current?.focus();
    }
  }, [done]);

  return (
    <>
      {integration.allowed_actions.includes(UPDATE_ACTION) ? (
        <Button
          variant="outlined"
          onClick={() => {
            setDone(false);
            setOpened(true);
          }}
        >
          {TEXTS.edit}
        </Button>
      ) : null}
      {done ? (
        <Alert ref={alertRef} tabIndex={-1} severity="success" className="tw-w-full">
          {TEXTS.saved}
        </Alert>
      ) : null}
      {opened && saved !== null ? (
        <EditIntegrationDialog
          organizationId={organizationId}
          integration={integration}
          saved={saved}
          onClose={() => setOpened(false)}
          onSaved={() => {
            setOpened(false);
            setDone(true);
          }}
        />
      ) : null}
    </>
  );
}
