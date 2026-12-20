"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import MuiLink from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { type FormEvent, useEffect, useId, useMemo, useRef, useState } from "react";
import { useForm } from "react-hook-form";

import { type ConnectedIntegration, useCreateIntegration } from "../hooks/useIntegrationMutations";
import type { Provider } from "../hooks/useProviderCatalog";
import { untestedConnectionText } from "../lib/connection-messages";
import { integrationPath } from "../lib/integration-paths";
import {
  type ConnectionOutput,
  connectionResolver,
  type ConnectionValues,
  connectionValuesFor,
  EMPTY_CONNECTION,
} from "../lib/create-integration-form";
import { type CreateStep, type Refusal, refusalOf } from "../lib/create-integration-refusal";
import { isUncertain } from "../lib/uncertain";
import { DetailsStep, FieldsStep, FocusedHeading, ProviderStep } from "./CreateIntegrationSteps";

// "Conectar proveedor" (RF-INT-02, spec §14 "Alta", design.md §3.9, §4.1): provider → name and
// environment → the fields the adapter declares → save, which tests the connection (RN-INT-22).
// The result is the backend's `201`, never assumed: connected, or saved without a test that could
// answer. A refusal stays in the dialog, in the step and field it is about
// (lib/create-integration-refusal.ts).
//
// Credentials (RN-INT-04, C-06) live in the form of this component and nowhere else: the mutation
// forgets them when it settles (useIntegrationMutations.ts), and the form is emptied when it ends,
// when the provider changes, on a refusal without a second try and when the dialog goes away (by
// closing it or with the screen, as on a change of company). An error that can be corrected keeps
// them in the open form. The form is a POST: if a native submit ever got through, the values would
// not end in the URL.
export const CREATE_INTEGRATION_TEXTS = {
  title: "Conectar proveedor",
  cancel: "Cancelar",
  back: "Atrás",
  next: "Siguiente",
  connect: "Conectar",
  close: "Cerrar",
  testing: "Probando la conexión con el proveedor. Puede tardar unos segundos.",
  connected: "Integración conectada",
  connectedText: (name: string) => `"${name}" se guardó y la prueba de conexión salió bien.`,
  untested: "Integración guardada sin poder probar la conexión",
  untestedText: (name: string) =>
    `"${name}" se guardó, pero no admite cobros hasta que una prueba de conexión salga bien. No la cargues de nuevo: probá la conexión más tarde desde su detalle.`,
  openDetail: "Ver la integración",
} as const;

const TEXTS = CREATE_INTEGRATION_TEXTS;

function ConnectionOutcome({ created }: Readonly<{ created: ConnectedIntegration }>) {
  const { id, name, connected, reason } = created;
  return (
    <>
      <FocusedHeading>{connected ? TEXTS.connected : TEXTS.untested}</FocusedHeading>
      <Alert severity={connected ? "success" : "warning"}>
        {connected
          ? TEXTS.connectedText(name)
          : `${untestedConnectionText(reason)} ${TEXTS.untestedText(name)}`}
      </Alert>
      {connected ? null : (
        <MuiLink component={NextLink} href={integrationPath(id)}>
          {TEXTS.openDetail}
        </MuiLink>
      )}
    </>
  );
}

// The backend compares the names without spaces at both ends nor case (`domain/names.py`).
const nameKey = (name: string) => name.trim().toLowerCase();

export type CreateIntegrationDialogProps = Readonly<{
  organizationId: string;
  onClose: () => void;
}>;

export function CreateIntegrationDialog({ organizationId, onClose }: CreateIntegrationDialogProps) {
  const titleId = useId();
  const alertRef = useRef<HTMLDivElement>(null);
  const [step, setStep] = useState<CreateStep>("provider");
  const [provider, setProvider] = useState<Provider | null>(null);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [created, setCreated] = useState<ConnectedIntegration | null>(null);
  // The names sent with an unknown outcome: one of them may already be saved.
  const [uncertainNames, setUncertainNames] = useState<ReadonlySet<string>>(new Set());
  const create = useCreateIntegration(organizationId);
  const resolver = useMemo(() => connectionResolver(provider), [provider]);
  const { control, formState, getValues, handleSubmit, reset, setError, setFocus, trigger } =
    useForm<ConnectionValues, unknown, ConnectionOutput>({
      defaultValues: EMPTY_CONNECTION,
      resolver,
    });
  const sending = create.isPending;
  const busy = formState.isSubmitting || sending;
  const finished = created !== null || refusal?.final === true;

  useEffect(() => () => reset(EMPTY_CONNECTION), [reset]);

  // After a refusal the focus goes to what there is to correct, once the fields are enabled again.
  useEffect(() => {
    if (refusal === null || busy) {
      return;
    }
    const [first] = refusal.fields;
    if (first === undefined) {
      alertRef.current?.focus();
    } else {
      setFocus(first.name);
    }
  }, [refusal, busy, setFocus]);

  function goTo(next: CreateStep) {
    setRefusal(null);
    setStep(next);
  }

  function pickProvider(picked: Provider) {
    // Another provider asks for other fields: what was typed for the previous one is dropped.
    if (picked.provider_code !== provider?.provider_code) {
      reset(connectionValuesFor(picked, getValues("name")));
    }
    setProvider(picked);
    goTo("details");
  }

  function refuse(refused: Refusal) {
    if (refused.final) {
      reset(EMPTY_CONNECTION);
    }
    for (const { name, message } of refused.fields) {
      setError(name, { type: "server", message });
    }
    setStep(refused.step);
    setRefusal(refused);
  }

  const send = handleSubmit(async (values) => {
    if (provider === null) {
      return;
    }
    try {
      const answer = await create.mutateAsync({
        provider_code: provider.provider_code,
        ...values,
      });
      reset(EMPTY_CONNECTION);
      setCreated(answer);
    } catch (error) {
      refuse(refusalOf(error, provider, uncertainNames.has(nameKey(values.name))));
      if (isUncertain(error)) {
        setUncertainNames((names) => new Set(names).add(nameKey(values.name)));
      }
    }
  });

  async function checkDetails() {
    if (await trigger(["name", "environment"], { shouldFocus: true })) {
      goTo("fields");
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (step === "fields") {
      setRefusal(null);
      void send();
    } else if (step === "details") {
      void checkDetails();
    }
  }

  function currentStep() {
    if (created !== null) {
      return <ConnectionOutcome created={created} />;
    }
    if (refusal?.final) {
      return null;
    }
    if (provider === null || step === "provider") {
      return <ProviderStep organizationId={organizationId} onPick={pickProvider} />;
    }
    return step === "details" ? (
      <DetailsStep provider={provider} control={control} />
    ) : (
      <FieldsStep provider={provider} control={control} disabled={sending} />
    );
  }

  return (
    <Dialog
      open
      fullWidth
      maxWidth="sm"
      onClose={busy ? undefined : onClose}
      aria-labelledby={titleId}
    >
      <form noValidate method="post" onSubmit={onSubmit}>
        <DialogTitle id={titleId}>{TEXTS.title}</DialogTitle>
        <DialogContent className="tw-flex tw-flex-col tw-gap-4">
          {refusal?.message ? (
            <Alert ref={alertRef} severity={refusal.uncertain ? "warning" : "error"} tabIndex={-1}>
              {refusal.message}
            </Alert>
          ) : null}
          {currentStep()}
          <Typography role="status" variant="body2" color="text.secondary">
            {sending ? TEXTS.testing : null}
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} disabled={busy}>
            {finished ? TEXTS.close : TEXTS.cancel}
          </Button>
          {finished || step === "provider" ? null : (
            <>
              <Button
                onClick={() => goTo(step === "fields" ? "details" : "provider")}
                disabled={busy}
              >
                {TEXTS.back}
              </Button>
              <Button type="submit" variant="contained" loading={busy}>
                {step === "fields" ? TEXTS.connect : TEXTS.next}
              </Button>
            </>
          )}
        </DialogActions>
      </form>
    </Dialog>
  );
}
