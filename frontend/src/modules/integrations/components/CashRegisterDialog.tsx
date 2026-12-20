"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Typography from "@mui/material/Typography";
import { type FormEvent, useEffect, useId, useMemo, useRef, useState } from "react";
import { type Control, type Path, useForm, useWatch } from "react-hook-form";

import { type BranchLink, useBranchLinkAction } from "../hooks/useBranchLinks";
import {
  type CashRegister,
  createCashRegister,
  type NewCashRegister,
  type RegisterMode,
  renameCashRegister,
} from "../hooks/useCashRegisters";
import { useProviderPos } from "../hooks/useProviderLookups";
import { posLookupErrorText, registerRefusalOf } from "../lib/cash-register-errors";
import {
  registerBody,
  type RegisterOutput,
  registerResolver,
  type RegisterValues,
  registerValues,
} from "../lib/cash-register-form";
import type { ActionRefusal } from "../lib/integration-action-errors";
import { nameKey } from "../lib/uncertain";
import { ImportField, ModeField, TypedField } from "./ProviderReferenceFields";

// "Crear caja" and "Editar caja" (RF-INT-09, RN-INT-12, design.md §3.9, §4.6) of one link: its name
// and, on creating, where its point of sale comes from, by what the provider manages. Creating or
// importing calls the provider, so it can take a while: it is sent once and cannot be closed
// meanwhile. It closes only with the backend's answer that it was done; a refusal stays in it,
// under its field or above them all (lib/cash-register-errors.ts).
export const CASH_REGISTER_DIALOG_TEXTS = {
  title: "Crear caja",
  editTitle: "Editar caja",
  editHint: "Cambia el nombre solo en el Hub: el punto de venta del proveedor queda como está.",
  name: "Nombre de la caja",
  mode: "Punto de venta en el proveedor",
  modes: {
    create: "Crear un punto de venta nuevo en el proveedor",
    import: "Importar un punto de venta que ya existe en el proveedor",
    manual: "Cargar la referencia a mano",
  },
  reference: "Referencia del punto de venta",
  pos: "Punto de venta para importar",
  search: "Buscar puntos de venta",
  noPos:
    "El local de este vínculo no tiene puntos de venta en el proveedor. Podés crear uno nuevo.",
  noStore:
    "Este vínculo no tiene un local en el proveedor, así que no hay puntos de venta para importar. Cerrá esta ventana y revisá el vínculo.",
  sending: "Guardando la caja. Puede tardar unos segundos.",
  cancel: "Cancelar",
  close: "Cerrar",
  save: "Crear caja",
  saveEdit: "Guardar",
} as const;

const TEXTS = CASH_REGISTER_DIALOG_TEXTS;

function ImportPosField({
  organizationId,
  link,
  control,
  disabled,
}: Readonly<{
  organizationId: string;
  link: BranchLink;
  control: Control<RegisterValues, unknown, RegisterOutput>;
  disabled: boolean;
}>) {
  return (
    <ImportField
      control={control}
      name="provider_ref"
      label={TEXTS.pos}
      disabled={disabled}
      searchLabel={TEXTS.search}
      noneText={link.store_ref === "" ? TEXTS.noStore : TEXTS.noPos}
      lookup={useProviderPos(organizationId, link.id)}
      errorText={posLookupErrorText}
    />
  );
}

type Sent =
  | Readonly<{ kind: "create"; body: NewCashRegister }>
  | Readonly<{ kind: "update"; registerId: string; name: string }>;

const save = (target: Parameters<typeof createCashRegister>[0], sent: Sent) =>
  sent.kind === "create" ? createCashRegister(target, sent.body) : renameCashRegister(target, sent);

// What a register is told by if an earlier try saved it: its name or its point of sale.
const sentKeys = ({ name, provider_ref: ref }: RegisterOutput) => [
  `name:${nameKey(name)}`,
  ...(ref ? [`ref:${ref}`] : []),
];

export type CashRegisterDialogProps = Readonly<{
  organizationId: string;
  link: BranchLink;
  // `null`: a new one, with one of these modes; `RENAME_MODES` for one that exists.
  register: CashRegister | null;
  modes: readonly RegisterMode[];
  onClose: () => void;
  onSaved: () => void;
}>;

export function CashRegisterDialog({
  organizationId,
  link,
  register,
  modes,
  onClose,
  onSaved,
}: CashRegisterDialogProps) {
  const titleId = useId();
  const alertRef = useRef<HTMLDivElement>(null);
  const [refusal, setRefusal] = useState<ActionRefusal | null>(null);
  // What was sent with an unknown outcome: one of them may already be saved.
  const [uncertainSent, setUncertainSent] = useState<ReadonlySet<string>>(new Set());
  const { pending, start } = useBranchLinkAction(organizationId, link.integration_id, save);
  const { control, handleSubmit, resetField, setError, setFocus } = useForm<
    RegisterValues,
    unknown,
    RegisterOutput
  >({
    defaultValues: registerValues(register?.name ?? "", modes),
    resolver: useMemo(() => registerResolver(modes), [modes]),
  });
  const mode = useWatch({ control, name: "mode" });
  const final = refusal?.final === true;

  useEffect(() => {
    if (refusal === null || pending) {
      return;
    }
    const [first] = refusal.fields;
    if (first === undefined) {
      alertRef.current?.focus();
    } else {
      setFocus(first.name as Path<RegisterValues>);
    }
  }, [refusal, pending, setFocus]);

  const send = handleSubmit(async (values) => {
    setRefusal(null);
    const kind = register === null ? "create" : "update";
    const outcome = await start(
      register === null
        ? { kind: "create", body: registerBody(link.branch_id, values) }
        : { kind: "update", registerId: register.id, name: values.name },
    );
    if (outcome === undefined) {
      return;
    }
    if (outcome.ok) {
      onSaved();
      return;
    }
    const keys = sentKeys(values);
    const refused = registerRefusalOf(outcome.error, kind, {
      mode: values.mode,
      afterUncertain: keys.some((key) => uncertainSent.has(key)),
    });
    if (refused.uncertain) {
      setUncertainSent((seen) => new Set([...seen, ...keys]));
    }
    for (const { name, message } of refused.fields) {
      setError(name as Path<RegisterValues>, { type: "server", message });
    }
    setRefusal(refused);
  });

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void send();
  }

  return (
    <Dialog
      open
      fullWidth
      maxWidth="sm"
      onClose={pending ? undefined : onClose}
      aria-labelledby={titleId}
    >
      <form noValidate method="post" onSubmit={onSubmit}>
        <DialogTitle id={titleId}>{register === null ? TEXTS.title : TEXTS.editTitle}</DialogTitle>
        <DialogContent className="tw-flex tw-flex-col tw-gap-4">
          {refusal === null ? null : (
            <Alert ref={alertRef} severity={refusal.uncertain ? "warning" : "error"} tabIndex={-1}>
              {refusal.message}
            </Alert>
          )}
          {final ? null : (
            <>
              {register === null ? null : <Typography variant="body2">{TEXTS.editHint}</Typography>}
              <TypedField control={control} name="name" label={TEXTS.name} disabled={pending} />
              {modes.length > 1 ? (
                <ModeField
                  control={control}
                  name="mode"
                  label={TEXTS.mode}
                  modes={modes}
                  texts={TEXTS.modes}
                  disabled={pending}
                  onChange={() => resetField("provider_ref")}
                />
              ) : null}
              {mode === "manual" ? (
                <TypedField
                  control={control}
                  name="provider_ref"
                  label={TEXTS.reference}
                  disabled={pending}
                />
              ) : null}
              {mode === "import" ? (
                <ImportPosField
                  organizationId={organizationId}
                  link={link}
                  control={control}
                  disabled={pending}
                />
              ) : null}
            </>
          )}
          <Typography role="status" variant="body2" color="text.secondary">
            {pending ? TEXTS.sending : null}
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} disabled={pending}>
            {final ? TEXTS.close : TEXTS.cancel}
          </Button>
          {final ? null : (
            <Button type="submit" variant="contained" loading={pending}>
              {register === null ? TEXTS.save : TEXTS.saveEdit}
            </Button>
          )}
        </DialogActions>
      </form>
    </Dialog>
  );
}
