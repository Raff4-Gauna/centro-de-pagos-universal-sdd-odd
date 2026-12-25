"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Typography from "@mui/material/Typography";
import {
  type FormEvent,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useForm } from "react-hook-form";

import { ErrorNotice } from "@/components/ErrorNotice";
import { zodResolver } from "@/lib/form-resolver";

import type { Integration } from "../hooks/useIntegrations";
import {
  reactivateWithCredentials,
  replaceCredentials,
  type SavedCredentials,
  useIntegrationAction,
} from "../hooks/useIntegrationLifecycle";
import { useProviderCatalog } from "../hooks/useProviderCatalog";
import { untestedConnectionText } from "../lib/connection-messages";
import { type ActionRefusal, actionRefusalOf } from "../lib/integration-action-errors";
import {
  type FieldSpec,
  initialSchemaValues,
  type SchemaOutput,
  schemaToZod,
  type SchemaValues,
} from "../lib/schema-to-zod";
import { SchemaFields } from "./SchemaFields";

// "Reemplazar credenciales", and reactivating a disconnected integration with a new set, which is
// the same form (RF-INT-04, RF-INT-06, RN-INT-04, RN-INT-22, design.md §3.9, §4.3, §6.1). The fields
// are the credentials section of the provider's schema, from the catalog, and start empty: nothing
// is preloaded, not even the public ones. Saving tests the connection first; the result is the
// backend's `200`, never assumed. The button shows only with `integration.replace_credentials`
// (or `integration.reactivate`, for a disconnected one) in the integration's `allowed_actions`.
//
// Credentials (C-06) live in the form of the open dialog and nowhere else: the mutation forgets
// them when it settles (useIntegrationLifecycle.ts) and the form is emptied on saving, on a refusal
// without a second try and when the dialog goes away. An error that can be corrected keeps them in
// the open form. It cannot be closed while it saves. Refusals: lib/integration-action-errors.ts.
export const CREDENTIALS_TEXTS = {
  replace: "Reemplazar credenciales",
  reactivate: "Reactivar con credenciales nuevas",
  replaceTitle: "Reemplazar credenciales",
  reactivateTitle: "Reactivar la integración",
  replaceIntro:
    "Cargá el juego completo de credenciales. Antes de guardarlo se prueba la conexión: si el proveedor lo rechaza o es de otra cuenta, quedan las credenciales actuales.",
  reactivateIntro:
    "Para reactivarla cargá credenciales nuevas de la misma cuenta. Antes de guardarlas se prueba la conexión: si el proveedor las rechaza o son de otra cuenta, sigue desconectada.",
  secrets: "Los datos secretos no se vuelven a mostrar después de guardarlos.",
  loadingFields: "Cargando los datos que pide el proveedor",
  providerGone: "El proveedor ya no está disponible: no se pueden cargar credenciales nuevas.",
  cancel: "Cancelar",
  close: "Cerrar",
  save: "Guardar",
  reactivateSave: "Reactivar",
  testing: "Probando la conexión con el proveedor. Puede tardar unos segundos.",
  replaced: "Credenciales reemplazadas. La prueba de conexión salió bien.",
  reactivated: "Integración reactivada. La prueba de conexión salió bien.",
  untested: (reason: string | null) =>
    `${untestedConnectionText(reason)} Las credenciales se guardaron, pero la integración no admite cobros hasta que una prueba de conexión salga bien. No las cargues de nuevo: probá la conexión más tarde.`,
} as const;

const TEXTS = CREDENTIALS_TEXTS;
const REPLACE_ACTION = "integration.replace_credentials";
const REACTIVATE_ACTION = "integration.reactivate";

export type CredentialsMode = "replace" | "reactivate";
type Saved = Readonly<{ mode: CredentialsMode; result: SavedCredentials }>;

const RUNS = { replace: replaceCredentials, reactivate: reactivateWithCredentials } as const;

type FormProps = Readonly<{
  mode: CredentialsMode;
  specs: readonly FieldSpec[];
  action: ReturnType<typeof useIntegrationAction<SchemaOutput, SavedCredentials>>;
  onClose: () => void;
  onSaved: (result: SavedCredentials) => void;
}>;

function CredentialsForm({ mode, specs, action, onClose, onSaved }: FormProps) {
  const alertRef = useRef<HTMLDivElement>(null);
  const [refusal, setRefusal] = useState<ActionRefusal | null>(null);
  const [uncertainSeen, setUncertainSeen] = useState(false);
  const empty = useMemo(() => initialSchemaValues(specs), [specs]);
  const resolver = useMemo(() => zodResolver(schemaToZod(specs)), [specs]);
  const { control, formState, handleSubmit, reset, setError, setFocus } = useForm<
    SchemaValues,
    unknown,
    SchemaOutput
  >({ defaultValues: empty, resolver });
  const busy = formState.isSubmitting || action.pending;
  const final = refusal?.final === true;

  useEffect(() => () => reset(empty), [reset, empty]);

  useEffect(() => {
    if (refusal === null || busy) {
      return;
    }
    const [first] = refusal.fields;
    if (first === undefined || final) {
      alertRef.current?.focus();
    } else {
      setFocus(first.name);
    }
  }, [refusal, busy, final, setFocus]);

  const send = handleSubmit(async (credentials) => {
    setRefusal(null);
    const outcome = await action.start(credentials);
    if (outcome === undefined) {
      return;
    }
    if (outcome.ok) {
      reset(empty);
      onSaved(outcome.data);
      return;
    }
    const refused = actionRefusalOf(outcome.error, mode, {
      afterUncertain: uncertainSeen,
      specs,
    });
    if (refused.uncertain) {
      setUncertainSeen(true);
    }
    if (refused.final) {
      reset(empty);
    }
    for (const { name, message } of refused.fields) {
      setError(name, { type: "server", message });
    }
    setRefusal(refused);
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
          {mode === "replace" ? TEXTS.replaceIntro : TEXTS.reactivateIntro}
        </DialogContentText>
        {refusal === null ? null : (
          <Alert ref={alertRef} severity={refusal.uncertain ? "warning" : "error"} tabIndex={-1}>
            {refusal.message}
          </Alert>
        )}
        {final ? null : (
          <div className="tw-flex tw-flex-col">
            <SchemaFields fields={specs} control={control} disabled={action.pending} />
            {specs.some(({ secret }) => secret) ? (
              <Typography variant="body2" color="text.secondary">
                {TEXTS.secrets}
              </Typography>
            ) : null}
          </div>
        )}
        <Typography role="status" variant="body2" color="text.secondary">
          {action.pending ? TEXTS.testing : null}
        </Typography>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={busy}>
          {final ? TEXTS.close : TEXTS.cancel}
        </Button>
        {final ? null : (
          <Button type="submit" variant="contained" loading={busy}>
            {mode === "replace" ? TEXTS.save : TEXTS.reactivateSave}
          </Button>
        )}
      </DialogActions>
    </form>
  );
}

export type CredentialsDialogProps = Readonly<{
  organizationId: string;
  integration: Integration;
  mode: CredentialsMode;
  onClose: () => void;
  onSaved: (result: SavedCredentials) => void;
}>;

export function CredentialsDialog({
  organizationId,
  integration,
  mode,
  onClose,
  onSaved,
}: CredentialsDialogProps) {
  const titleId = useId();
  const catalog = useProviderCatalog(organizationId);
  const action = useIntegrationAction(organizationId, integration.id, RUNS[mode]);
  const provider = catalog.data?.find(
    ({ provider_code: code }) => code === integration.provider_code,
  );

  function body() {
    if (provider !== undefined) {
      return (
        <CredentialsForm
          mode={mode}
          specs={provider.fields.credentials}
          action={action}
          onClose={onClose}
          onSaved={onSaved}
        />
      );
    }
    return (
      <>
        <DialogContent>
          {catalog.isPending ? (
            <Typography role="status" aria-busy="true">
              {TEXTS.loadingFields}
            </Typography>
          ) : null}
          {catalog.isError ? (
            <ErrorNotice
              message={catalog.error.title}
              onRetry={() => void catalog.refetch()}
              retrying={catalog.isFetching}
            />
          ) : null}
          {catalog.isSuccess ? <Alert severity="warning">{TEXTS.providerGone}</Alert> : null}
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
      <DialogTitle id={titleId}>
        {mode === "replace" ? TEXTS.replaceTitle : TEXTS.reactivateTitle}
      </DialogTitle>
      {body()}
    </Dialog>
  );
}

// The button the detail shows, its dialog and what saving said. The dialog keeps the mode it was
// opened with: the integration is read again behind it, and after an uncertain answer its status
// may be another one. Following it would turn "Reactivar" into a replacement, or the other way.
// What saving said goes when the dialog opens again and when a test from the detail ends
// (`testsDone` grows, design.md §3.9, H-32): from then on the result of that test is what counts.
// If it had the focus when a test took it away, the button takes it; the dialog moves it itself.
export function CredentialsAction({
  organizationId,
  integration,
  testsDone,
}: Readonly<{ organizationId: string; integration: Integration; testsDone: number }>) {
  const alertRef = useRef<HTMLDivElement | null>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  // The notice had the focus when it went: read as React lets go of its node, just before it takes
  // the node off the page. No `blur` would tell: not every browser sends one for a removed node,
  // and React does not listen while it commits.
  const noticeHadFocus = useRef(false);
  const [opened, setOpened] = useState<CredentialsMode | null>(null);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [testsSeen, setTestsSeen] = useState(testsDone);
  if (testsSeen !== testsDone) {
    setTestsSeen(testsDone);
    setSaved(null);
  }
  const disconnected = integration.status === "disconnected";
  const needed = disconnected ? REACTIVATE_ACTION : REPLACE_ACTION;
  const mode: CredentialsMode = disconnected ? "reactivate" : "replace";

  const noticeRef = useCallback((node: HTMLDivElement | null) => {
    if (node === null) {
      noticeHadFocus.current = alertRef.current?.contains(document.activeElement) ?? false;
    }
    alertRef.current = node;
  }, []);

  useEffect(() => {
    if (saved !== null) {
      alertRef.current?.focus();
    }
  }, [saved]);

  // The notice went: its focus goes to the button, if there is one, unless the dialog opened. In
  // the same commit that removed it, so the focus is never left on the page's body.
  useLayoutEffect(() => {
    if (saved === null && noticeHadFocus.current) {
      noticeHadFocus.current = false;
      if (opened === null) {
        buttonRef.current?.focus();
      }
    }
  }, [saved, opened]);

  const done = saved?.mode === "replace" ? TEXTS.replaced : TEXTS.reactivated;
  return (
    <>
      {integration.allowed_actions.includes(needed) ? (
        <Button
          ref={buttonRef}
          variant="outlined"
          onClick={() => {
            setSaved(null);
            setOpened(mode);
          }}
        >
          {disconnected ? TEXTS.reactivate : TEXTS.replace}
        </Button>
      ) : null}
      {saved === null ? null : (
        <Alert
          ref={noticeRef}
          tabIndex={-1}
          severity={saved.result.connected ? "success" : "warning"}
          className="tw-w-full"
        >
          {saved.result.connected ? done : TEXTS.untested(saved.result.reason)}
        </Alert>
      )}
      {opened === null ? null : (
        <CredentialsDialog
          organizationId={organizationId}
          integration={integration}
          mode={opened}
          onClose={() => setOpened(null)}
          onSaved={(result) => {
            setOpened(null);
            setSaved({ mode: opened, result });
          }}
        />
      )}
    </>
  );
}
