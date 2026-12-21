"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import FormControlLabel from "@mui/material/FormControlLabel";
import Typography from "@mui/material/Typography";
import { type FormEvent, type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { type Path, useForm } from "react-hook-form";

import type { useEditIntegration } from "../hooks/useEditIntegration";
import { editRefusalOf } from "../lib/edit-integration-errors";
import {
  type EditChanges,
  editResolver,
  type EditValues,
  editValues,
  rebase,
  type Saved,
  undeclaredKeys,
} from "../lib/edit-integration-form";
import type { FieldSpec } from "../lib/schema-to-zod";
import { plainValue } from "./IntegrationDetailSections";
import { TypedField } from "./ProviderReferenceFields";
import { SchemaFields } from "./SchemaFields";

// The form of "Editar" (RF-INT-04, design.md §6.1). It keeps the values it started from: the
// integration is read again behind the dialog. If they are no longer the saved ones, saving writes
// nothing and says so (useEditIntegration.ts); the person checks and saves again.
//
// Saving the configuration replaces it whole, and the backend refuses what the schema does not
// declare: saved data out of the schema is erased. The person is told which (never its value:
// without the schema nobody knows if it is a secret) and accepts it with a checkbox, so a second
// press or a double click accepts nothing. Data that appears later has to be accepted again.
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
    "Este intento no se guardó: la integración cambió mientras la editabas. Los campos que no tocaste ya muestran lo guardado ahora. Revisá los datos y, si están bien, guardá de nuevo.",
  clash: "Si guardás, vas a reemplazar:",
  discard:
    "La integración tiene datos guardados que este formulario no conoce. Guardar la configuración los borra. Para conservarlos, cambiá solo el nombre, o cerrá y volvé a abrir la edición por si el proveedor sumó campos. Datos que se borran:",
  discardAccept: (keys: readonly string[]) => `Entiendo que se borran: ${keys.join(", ")}`,
} as const;

const TEXTS = EDIT_TEXTS;

type Notice = Readonly<{
  severity: "error" | "warning" | "info";
  text: ReactNode;
  final: boolean;
  // The first field with a message takes the focus; without one, the notice does.
  field?: Path<EditValues>;
}>;

// The saved data the person was told would be erased, and whether they accepted it.
type Discard = Readonly<{ keys: readonly string[]; accepted: boolean }>;

function Listed({ text, lines }: Readonly<{ text: string; lines: readonly string[] }>) {
  return (
    <>
      {text}
      <ul className="tw-mb-0 tw-mt-1 tw-break-words tw-pl-5">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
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

export function EditIntegrationForm({
  saved,
  specs: given,
  hint,
  action,
  onClose,
  onSaved,
}: FormProps) {
  const alertRef = useRef<HTMLDivElement>(null);
  // As they were when the form was drawn: what is read again behind it does not move them.
  const [specs] = useState(given);
  const [base, setBase] = useState(saved);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [discard, setDiscard] = useState<Discard | null>(null);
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
    const lines = [
      ...(nameClash ? [`${TEXTS.name}: ${now.name}`] : []),
      ...clashes.map(({ label, name }) => `${label}: ${plainValue(now.configuration[name])}`),
    ];
    const text =
      lines.length === 0 ? (
        TEXTS.moved
      ) : (
        <Listed text={`${TEXTS.moved} ${TEXTS.clash}`} lines={lines} />
      );
    setNotice({ severity: "warning", final: false, text });
  }

  // False, and asked for, while there is saved data to erase that was not accepted.
  function mayDiscard(): boolean {
    const keys = undeclaredKeys(base, specs);
    const told = keys.every((key) => discard?.keys.includes(key));
    if (keys.length === 0 || (told && discard?.accepted)) {
      return true;
    }
    setDiscard({ keys, accepted: false });
    const text = <Listed text={TEXTS.discard} lines={keys} />;
    setNotice({ severity: "warning", final: false, text });
    return false;
  }

  const send = handleSubmit(async (changes) => {
    setNotice(null);
    if (Object.keys(changes).length === 0) {
      setNotice({ severity: "info", text: TEXTS.unchanged, final: false });
      return;
    }
    if (changes.configuration !== undefined && !mayDiscard()) {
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
            {discard === null ? null : (
              <FormControlLabel
                control={
                  <Checkbox
                    checked={discard.accepted}
                    onChange={(_, accepted) => setDiscard({ ...discard, accepted })}
                  />
                }
                label={TEXTS.discardAccept(discard.keys)}
                disabled={action.pending}
              />
            )}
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
