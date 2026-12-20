"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useEffect, useId, useMemo, useRef, useState } from "react";
import { type Path, useForm, useWatch } from "react-hook-form";

import { ErrorNotice } from "@/components/ErrorNotice";

import { createBranchLink, type NewBranchLink, useBranchLinkAction } from "../hooks/useBranchLinks";
import type { Integration } from "../hooks/useIntegrations";
import { useProviderCatalog } from "../hooks/useProviderCatalog";
import { linkRefusalOf } from "../lib/branch-link-errors";
import {
  linkBody,
  linkModes,
  type LinkOutput,
  linkResolver,
  type LinkValues,
} from "../lib/branch-link-form";
import type { ActionRefusal } from "../lib/integration-action-errors";
import { ENVIRONMENT_LABELS } from "../lib/integration-labels";
import { type FieldSpec, initialSchemaValues } from "../lib/schema-to-zod";
import {
  ImportStoreField,
  ManualReferenceField,
  STORE_FIELD_TEXTS,
  StoreModeField,
} from "./BranchLinkStoreField";
import { SchemaFields } from "./SchemaFields";

// "Vincular integración" (RF-INT-10, RN-INT-23, design.md §3.9, §4.6): the integration, where its
// store comes from (BranchLinkStoreField.tsx) and the data the adapter declares for a link, from
// the catalog. Creating or importing calls the provider, so it can take a while: it is sent once
// and cannot be closed meanwhile. It closes only with the backend's `201`; a refusal stays in it,
// under its field or above them all (lib/branch-link-errors.ts).
export const BRANCH_LINK_DIALOG_TEXTS = {
  ...STORE_FIELD_TEXTS,
  title: "Vincular integración",
  integration: "Integración",
  noIntegrations:
    "No hay integraciones para vincular: tienen que estar activas, con su proveedor disponible y sin un vínculo con esta sucursal. Un vínculo desactivado se reactiva.",
  loadingFields: "Cargando los datos que pide el proveedor",
  providerGone: "El proveedor de esta integración ya no está disponible: no se puede vincular.",
  data: "Datos del vínculo",
  sending: "Creando el vínculo. Puede tardar unos segundos.",
  cancel: "Cancelar",
  close: "Cerrar",
  save: "Vincular",
} as const;

const TEXTS = BRANCH_LINK_DIALOG_TEXTS;

type LinkFormProps = Readonly<{
  id: string;
  organizationId: string;
  branchId: string;
  integration: Integration;
  specs: readonly FieldSpec[];
  action: ReturnType<typeof useBranchLinkAction<NewBranchLink>>;
  // An earlier try with this integration got an uncertain answer.
  uncertainSeen: boolean;
  onUncertain: () => void;
  onFinal: () => void;
  onLinked: () => void;
}>;

function LinkForm({
  id,
  organizationId,
  branchId,
  integration,
  specs,
  action,
  uncertainSeen,
  onUncertain,
  onFinal,
  onLinked,
}: LinkFormProps) {
  const alertRef = useRef<HTMLDivElement>(null);
  const [refusal, setRefusal] = useState<ActionRefusal | null>(null);
  const modes = useMemo(() => linkModes(integration), [integration]);
  const { control, handleSubmit, resetField, setError, setFocus } = useForm<
    LinkValues,
    unknown,
    LinkOutput
  >({
    defaultValues: { store_mode: "", store_ref: "", data: initialSchemaValues(specs) },
    resolver: useMemo(() => linkResolver(modes, specs), [modes, specs]),
  });
  const mode = useWatch({ control, name: "store_mode" });
  const { pending } = action;

  useEffect(() => {
    if (refusal === null || pending) {
      return;
    }
    const [first] = refusal.fields;
    if (first === undefined) {
      alertRef.current?.focus();
    } else {
      setFocus(first.name as Path<LinkValues>);
    }
  }, [refusal, pending, setFocus]);

  const send = handleSubmit(async (values) => {
    setRefusal(null);
    const outcome = await action.start(linkBody(branchId, values));
    if (outcome === undefined) {
      return;
    }
    if (outcome.ok) {
      onLinked();
      return;
    }
    const refused = linkRefusalOf(outcome.error, "create", {
      afterUncertain: uncertainSeen,
      specs,
    });
    if (refused.uncertain) {
      onUncertain();
    }
    if (refused.final) {
      onFinal();
    }
    for (const { name, message } of refused.fields) {
      setError(name as Path<LinkValues>, { type: "server", message });
    }
    setRefusal(refused);
  });

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void send();
  }

  const alert =
    refusal === null ? null : (
      <Alert ref={alertRef} severity={refusal.uncertain ? "warning" : "error"} tabIndex={-1}>
        {refusal.message}
      </Alert>
    );
  if (refusal?.final) {
    return alert;
  }
  return (
    <form
      id={id}
      noValidate
      method="post"
      onSubmit={onSubmit}
      className="tw-flex tw-flex-col tw-gap-4"
    >
      {alert}
      <StoreModeField
        modes={modes}
        control={control}
        disabled={pending}
        onChange={() => resetField("store_ref")}
      />
      {mode === "manual" ? <ManualReferenceField control={control} disabled={pending} /> : null}
      {mode === "import" ? (
        <ImportStoreField
          organizationId={organizationId}
          integrationId={integration.id}
          control={control}
          disabled={pending}
        />
      ) : null}
      {specs.length === 0 ? null : (
        <div role="group" aria-label={TEXTS.data} className="tw-flex tw-flex-col">
          <Typography component="h3" variant="subtitle2">
            {TEXTS.data}
          </Typography>
          <SchemaFields fields={specs} control={control} section="data" disabled={pending} />
        </div>
      )}
      <Typography role="status" variant="body2" color="text.secondary">
        {pending ? TEXTS.sending : null}
      </Typography>
    </form>
  );
}

export type BranchLinkDialogProps = Readonly<{
  organizationId: string;
  branchId: string;
  // The ones that can be linked with the branch now.
  integrations: readonly Integration[];
  onClose: () => void;
  onLinked: () => void;
}>;

export function BranchLinkDialog({
  organizationId,
  branchId,
  integrations,
  onClose,
  onLinked,
}: BranchLinkDialogProps) {
  const titleId = useId();
  const formId = useId();
  const catalog = useProviderCatalog(organizationId);
  // Kept as it was picked: after a failure the list is read again and may not bring it, and the
  // dialog still has to say what happened.
  const [picked, setPicked] = useState<Integration | null>(null);
  const [final, setFinal] = useState(false);
  // By integration and here, not in the form: picking another one and coming back starts a new form,
  // but the link may still have been made.
  const [uncertainIds, setUncertainIds] = useState<ReadonlySet<string>>(new Set());
  const action = useBranchLinkAction(organizationId, picked?.id ?? "", createBranchLink);
  const provider = catalog.data?.find(({ provider_code: code }) => code === picked?.provider_code);
  const options =
    picked === null || integrations.some(({ id }) => id === picked.id)
      ? integrations
      : [picked, ...integrations];

  function form() {
    if (picked === null) {
      return null;
    }
    if (provider !== undefined) {
      return (
        <LinkForm
          key={picked.id}
          id={formId}
          organizationId={organizationId}
          branchId={branchId}
          integration={picked}
          specs={provider.fields.branch_link}
          action={action}
          uncertainSeen={uncertainIds.has(picked.id)}
          onUncertain={() => setUncertainIds((ids) => new Set(ids).add(picked.id))}
          onFinal={() => setFinal(true)}
          onLinked={onLinked}
        />
      );
    }
    if (catalog.isPending) {
      return (
        <Typography role="status" aria-busy="true" variant="body2">
          {TEXTS.loadingFields}
        </Typography>
      );
    }
    return catalog.isError ? (
      <ErrorNotice
        message={catalog.error.title}
        onRetry={() => void catalog.refetch()}
        retrying={catalog.isFetching}
      />
    ) : (
      <Alert severity="warning">{TEXTS.providerGone}</Alert>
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
      <DialogContent className="tw-flex tw-flex-col tw-gap-4">
        {options.length === 0 ? (
          <Typography variant="body2">{TEXTS.noIntegrations}</Typography>
        ) : (
          <TextField
            select
            required
            fullWidth
            margin="dense"
            label={TEXTS.integration}
            value={picked?.id ?? ""}
            disabled={action.pending || final}
            onChange={({ target }) =>
              setPicked(options.find(({ id }) => id === target.value) ?? null)
            }
          >
            {options.map(({ id, name, provider_display_name: providerName, environment }) => (
              <MenuItem key={id} value={id}>
                {`${name} · ${providerName} · ${ENVIRONMENT_LABELS[environment]}`}
              </MenuItem>
            ))}
          </TextField>
        )}
        {form()}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={action.pending}>
          {final ? TEXTS.close : TEXTS.cancel}
        </Button>
        {provider === undefined || final ? null : (
          <Button type="submit" form={formId} variant="contained" loading={action.pending}>
            {TEXTS.save}
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}
