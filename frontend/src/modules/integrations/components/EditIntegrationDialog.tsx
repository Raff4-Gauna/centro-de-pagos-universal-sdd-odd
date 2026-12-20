"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Typography from "@mui/material/Typography";
import { type FormEvent, type ReactNode, useEffect, useId, useMemo, useRef, useState } from "react";
import { type Path, useForm } from "react-hook-form";

import { ErrorNotice } from "@/components/ErrorNotice";

import { useEditIntegration } from "../hooks/useEditIntegration";
import type { Integration } from "../hooks/useIntegrations";
import { useProviderCatalog } from "../hooks/useProviderCatalog";
import { editRefusalOf } from "../lib/edit-integration-errors";
import {
  type EditChanges,
  editResolver,
  type EditValues,
  editValues,
  rebase,
  type Saved,
  savedOf,
} from "../lib/edit-integration-form";
import type { FieldSpec } from "../lib/schema-to-zod";
import { plainValue } from "./IntegrationDetailSections";
import { TypedField } from "./ProviderReferenceFields";
import { SchemaFields } from "./SchemaFields";

// "Editar" in the detail of an integration (RF-INT-04, RN-INT-08, Q-450 a), design.md §3.9, §6.1):
// its name and its configuration, starting with what is saved. The button shows only with
// `integration.update` in the integration's `allowed_actions`. No credential is shown or asked for:
// they have their own dialog (CredentialsDialog). The fields come from the provider's schema, in
// the catalog. Without the provider only the name can be changed (the backend has no schema to
// check the rest), and the same if the schema marks a field of the configuration as secret: its
// value is never known here, and sending the configuration without it would erase it.
//
// The form keeps the values it started from: the integration is read again behind the dialog. If
// they are no longer the saved ones, saving writes nothing and says so (useEditIntegration.ts); the
// person checks and saves again. It cannot be closed while it saves.
export const EDIT_TEXTS = {
  edit: "Editar",
  title: "Editar la integración",
  intro: "El ambiente no se puede cambiar, y las credenciales se reemplazan aparte.",
  untested: "Cambiar la configuración no prueba la conexión.",
  name: "Nombre",
  loadingFields: "Cargando los datos de la integración",
  providerGone: "El proveedor ya no está disponible: solo se puede cambiar el nombre.",
  secretConfiguration:
    "La configuración de este proveedor no se puede cambiar desde acá: solo el nombre.",
  cancel: "Cancelar",
  close: "Cerrar",
  save: "Guardar",
  saving: "Guardando los cambios.",
  saved: "Cambios guardados.",
  unchanged: "No hay cambios para guardar.",
  moved:
    "La integración cambió mientras la editabas y todavía no se guardó nada. Los campos que no tocaste ya muestran lo guardado ahora. Revisá los datos y, si están bien, guardá de nuevo.",
  clash: "Si guardás, vas a reemplazar:",
} as const;

const TEXTS = EDIT_TEXTS;
const UPDATE_ACTION = "integration.update";

type Notice = Readonly<{
  severity: "error" | "warning" | "info";
  text: ReactNode;
  final: boolean;
  // The first field with a message takes the focus; without one, the notice does.
  field?: Path<EditValues>;
}>;

type Clash = Readonly<{ label: string; value: string }>;

function MovedText({ clashes }: Readonly<{ clashes: readonly Clash[] }>) {
  return (
    <>
      {TEXTS.moved}
      {clashes.length === 0 ? null : (
        <>
          {` ${TEXTS.clash}`}
          <ul className="tw-mb-0 tw-mt-1 tw-break-words tw-pl-5">
            {clashes.map(({ label, value }) => (
              <li key={label}>{`${label}: ${value}`}</li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

type FormProps = Readonly<{
  saved: Saved;
  specs: readonly FieldSpec[];
  hint: string | null;
  action: ReturnType<typeof useEditIntegration>;
  onClose: () => void;
  onSaved: () => void;
}>;

function EditForm({ saved, specs: given, hint, action, onClose, onSaved }: FormProps) {
  const alertRef = useRef<HTMLDivElement>(null);
  // As they were when the form was drawn: what is read again behind it does not move them.
  const [specs] = useState(given);
  const [base, setBase] = useState(saved);
  const [notice, setNotice] = useState<Notice | null>(null);
  const resolver = useMemo(() => editResolver(base, specs), [base, specs]);
  const { control, formState, getValues, handleSubmit, reset, setError, setFocus } = useForm<
    EditValues,
    unknown,
    EditChanges
  >({ defaultValues: editValues(saved, specs), resolver });
  const busy = formState.isSubmitting || action.pending;
  const final = notice?.final === true;

  useEffect(() => {
    if (notice === null || busy) {
      return;
    }
    if (notice.field === undefined || final) {
      alertRef.current?.focus();
    } else {
      setFocus(notice.field);
    }
  }, [notice, busy, final, setFocus]);

  function follow(now: Saved) {
    const { values, nameClash, clashes } = rebase(getValues(), base, now, specs);
    reset(values);
    setBase(now);
    const name = nameClash ? [{ label: TEXTS.name, value: now.name }] : [];
    const fields = clashes.map((spec) => ({
      label: spec.label,
      value: plainValue(now.configuration[spec.name]),
    }));
    const text = <MovedText clashes={[...name, ...fields]} />;
    setNotice({ severity: "warning", final: false, text });
  }

  const send = handleSubmit(async (changes) => {
    setNotice(null);
    if (Object.keys(changes).length === 0) {
      setNotice({ severity: "info", text: TEXTS.unchanged, final: false });
      return;
    }
    const outcome = await action.start({ base, changes });
    if (outcome === undefined) {
      return;
    }
    if (outcome.ok) {
      if (outcome.data.now === null) {
        onSaved();
      } else {
        follow(outcome.data.now);
      }
      return;
    }
    const refused = editRefusalOf(outcome.error, specs);
    for (const { name, message } of refused.fields) {
      setError(name as Path<EditValues>, { type: "server", message });
    }
    setNotice({
      severity: refused.uncertain ? "warning" : "error",
      text: refused.message,
      final: refused.final,
      field: refused.fields[0]?.name as Path<EditValues> | undefined,
    });
  });

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!final) {
      void send();
    }
  }

  return (
    <form noValidate method="post" onSubmit={onSubmit}>
      <DialogContent className="tw-flex tw-flex-col tw-gap-4">
        <DialogContentText>
          {specs.length === 0 ? TEXTS.intro : `${TEXTS.intro} ${TEXTS.untested}`}
        </DialogContentText>
        {notice === null ? null : (
          <Alert ref={alertRef} severity={notice.severity} tabIndex={-1}>
            {notice.text}
          </Alert>
        )}
        {final ? null : (
          <div className="tw-flex tw-flex-col tw-gap-1">
            <TypedField
              control={control}
              name="name"
              label={TEXTS.name}
              disabled={action.pending}
            />
            <SchemaFields
              fields={specs}
              section="configuration"
              control={control}
              disabled={action.pending}
            />
            {hint === null ? null : (
              <Typography variant="body2" color="text.secondary">
                {hint}
              </Typography>
            )}
          </div>
        )}
        <Typography role="status" variant="body2" color="text.secondary">
          {action.pending ? TEXTS.saving : null}
        </Typography>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={busy}>
          {final ? TEXTS.close : TEXTS.cancel}
        </Button>
        {final ? null : (
          <Button type="submit" variant="contained" loading={busy}>
            {TEXTS.save}
          </Button>
        )}
      </DialogActions>
    </form>
  );
}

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
  const catalog = useProviderCatalog(organizationId);
  const action = useEditIntegration(organizationId, integration.id);

  function body() {
    if (catalog.data !== undefined) {
      const provider = catalog.data.find(
        ({ provider_code: code }) => code === integration.provider_code,
      );
      return (
        <EditForm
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
