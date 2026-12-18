import type { Path } from "react-hook-form";

import { ApiError, type ProblemFieldError } from "@/lib/problem";

import type { Provider } from "../hooks/useProviderCatalog";
import { refusedConnectionText } from "./connection-messages";
import { CONNECTION_FORM_ERRORS, type ConnectionValues } from "./create-integration-form";
import { SCHEMA_FIELD_ERRORS } from "./schema-to-zod";

// What "Conectar proveedor" does with a failed request (design.md §6.2): which step shows it, the
// message of each field and the one above them. Every text is the UI's own, chosen by `code`,
// `reason` and the name of a field the schema declares: neither the `detail` nor a message of the
// answer is shown next to credentials (RN-INT-04, Q-443 a). Only the fixed `title` of a code
// without a text here is.
//
// `final`: trying again cannot work (no permission, suspended company, session over). The dialog
// drops everything typed and only closes. With any other error the form stays as it was, secrets
// included, only in memory and while the dialog is open: what is wrong is usually one field, and
// the others would have to be copied from the provider's panel again.
export type CreateStep = "provider" | "details" | "fields";
export type ConnectionField = Path<ConnectionValues>;
export type Refusal = Readonly<{
  step: CreateStep;
  fields: readonly Readonly<{ name: ConnectionField; message: string }>[];
  message: string | null;
  final: boolean;
}>;

export const REFUSAL_TEXTS = {
  account_already_connected:
    "Esa cuenta ya está conectada en el Hub. Para conectar otra, cargá sus credenciales. No se guardó nada.",
  organization_suspended:
    "La empresa está suspendida: no se pueden conectar proveedores. No se guardó nada.",
  forbidden: "No tenés permiso para conectar proveedores. No se guardó nada.",
  providerGone: "Ese proveedor ya no está disponible. Elegí otro.",
  tooLarge: "Los datos cargados superan el tamaño permitido. Acortalos y volvé a intentarlo.",
  schemaChanged:
    "Los datos que pide el proveedor cambiaron. Cerrá esta ventana y volvé a empezar la conexión.",
  invalid: "Hay datos que no se aceptan. Revisalos y volvé a intentarlo.",
  uncertain:
    "No pudimos confirmar si la integración se guardó. Cerrar esta ventana no cambia lo que se haya guardado, pero descarta los datos cargados: revisá la lista de integraciones y, si aparece, no hace falta volver a conectarla.",
  probablySaved:
    "Ya hay una integración activa con ese nombre, y como no pudimos confirmar el intento anterior, probablemente sea esa. Cerrá esta ventana y revisala en la lista de integraciones antes de volver a conectarla.",
} as const;

const FINAL_CODES: ReadonlySet<string> = new Set([
  "organization_suspended",
  "organization_not_found",
  "forbidden",
]);

function sectionFieldMessage(
  provider: Provider,
  { field, code }: ProblemFieldError,
): string | null {
  const [section, name] = field.split(".", 2);
  if (section !== "credentials" && section !== "configuration") {
    return null;
  }
  const spec = provider.fields[section].find((declared) => declared.name === name);
  if (spec === undefined) {
    return null;
  }
  return code === "required"
    ? SCHEMA_FIELD_ERRORS.required(spec.label)
    : SCHEMA_FIELD_ERRORS.invalid(spec.label);
}

function nameMessage(code: string): string {
  if (code === "required" || code === "blank") {
    return CONNECTION_FORM_ERRORS.nameRequired;
  }
  return code === "max_length"
    ? CONNECTION_FORM_ERRORS.nameTooLong
    : CONNECTION_FORM_ERRORS.nameInvalid;
}

function fieldMessage(provider: Provider, error: ProblemFieldError): string | null {
  if (error.field === "name") {
    return nameMessage(error.code);
  }
  return error.field === "environment"
    ? CONNECTION_FORM_ERRORS.environment
    : sectionFieldMessage(provider, error);
}

// An error of a whole section, or of a field this form does not have.
function looseMessage(code: string): string {
  if (code === "too_large") {
    return REFUSAL_TEXTS.tooLarge;
  }
  return code === "unknown_field" ? REFUSAL_TEXTS.schemaChanged : REFUSAL_TEXTS.invalid;
}

function isDetail(field: string): boolean {
  return field === "name" || field === "environment";
}

function invalidRefusal(provider: Provider, errors: readonly ProblemFieldError[]): Refusal {
  if (errors.some(({ field }) => field === "provider_code")) {
    return { step: "provider", fields: [], message: REFUSAL_TEXTS.providerGone, final: false };
  }
  const messages = new Map<string, string>();
  let message: string | null = null;
  for (const error of errors) {
    const text = fieldMessage(provider, error);
    if (text === null) {
      message ??= looseMessage(error.code);
    } else if (!messages.has(error.field)) {
      messages.set(error.field, text);
    }
  }
  // Those of the earlier step first: it is the one shown, and the first one takes the focus.
  const fields = [...messages]
    .map(([name, text]) => ({ name: name as ConnectionField, message: text }))
    .sort((left, right) => Number(isDetail(right.name)) - Number(isDetail(left.name)));
  return {
    step: fields[0] !== undefined && isDetail(fields[0].name) ? "details" : "fields",
    fields,
    message: message ?? (fields.length === 0 ? REFUSAL_TEXTS.invalid : null),
    final: false,
  };
}

function general(message: string, final = false): Refusal {
  return { step: "fields", fields: [], message, final };
}

// The request may have arrived even if its answer did not: no network, a 5xx (the BFF's timeout
// among them) or an answer that is not the contract's. `organization_busy` is the one 5xx that
// assures nothing was written.
export function isUncertain(error: unknown): boolean {
  return (
    !(error instanceof ApiError) ||
    (error.code !== "organization_busy" && (error.status < 400 || error.status >= 500))
  );
}

// `afterUncertain`: a send of this dialog with the same name had an unknown outcome. Then a
// `conflict` is most likely that one, saved: asking for another name would invite a duplicate.
export function refusalOf(error: unknown, provider: Provider, afterUncertain = false): Refusal {
  if (!(error instanceof ApiError) || isUncertain(error)) {
    return general(REFUSAL_TEXTS.uncertain);
  }
  switch (error.code) {
    case "validation_error":
      return invalidRefusal(provider, error.fieldErrors);
    case "connection_test_failed":
      return general(refusedConnectionText(error.reason));
    case "conflict":
      if (afterUncertain) {
        return general(REFUSAL_TEXTS.probablySaved);
      }
      return {
        step: "details",
        fields: [{ name: "name", message: CONNECTION_FORM_ERRORS.nameTaken }],
        message: null,
        final: false,
      };
    case "account_already_connected":
    case "organization_suspended":
    case "forbidden":
      return general(REFUSAL_TEXTS[error.code], FINAL_CODES.has(error.code));
    default:
      return general(error.title, FINAL_CODES.has(error.code) || error.status === 401);
  }
}
