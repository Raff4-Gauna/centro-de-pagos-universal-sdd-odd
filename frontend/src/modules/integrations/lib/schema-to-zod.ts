import { z } from "zod";

import type { components } from "@/types/api";

// The fields an adapter declares (catalog, RF-INT-01) as the zod schema of their form (RN-INT-07,
// design.md §3.9). It gives the answers of the backend's `validate_section`
// (`domain/field_validation.py`) so the person sees the mistake at once; the backend validates
// again and has the last word. What the client cannot judge in the same way is left to it.
//
// Every form value is text ("" is "not informed"); the output is the section to send: empty
// optional fields are left out, an `integer` is a number, a `boolean` a boolean, and a `decimal`
// stays text (C-02: never a float). Nothing is trimmed, because the backend does not trim.
// A message names the field by its label and never carries the value (RN-INT-04).
export type FieldSpec = components["schemas"]["ProviderFieldSpec"];
export type SchemaValues = Record<string, string>;
export type SchemaOutput = Record<string, string | number | boolean>;

// The backend's cap for any text, whatever `max_length` says.
export const MAX_TEXT_LENGTH = 2048;

export const SCHEMA_FIELD_ERRORS = {
  required: (label: string) => `Completá "${label}".`,
  invalid: (label: string) => `"${label}" no tiene el formato esperado.`,
  tooLong: (label: string, limit: number) => `"${label}": como máximo ${limit} caracteres.`,
  option: (label: string) => `Elegí una opción de la lista en "${label}".`,
  integer: (label: string) => `"${label}" tiene que ser un número entero.`,
  tooBig: (label: string) => `"${label}" es un número demasiado grande.`,
  decimal: (label: string) =>
    `"${label}" tiene que ser un número, con punto si lleva decimales (por ejemplo, 12.5).`,
  places: (label: string, places: number) =>
    places === 0
      ? `"${label}" no admite decimales.`
      : `"${label}": como máximo ${places} decimales.`,
  min: (label: string, limit: number | string) => `"${label}" tiene que ser ${limit} o más.`,
  max: (label: string, limit: number | string) => `"${label}" tiene que ser ${limit} o menos.`,
} as const;

type Reading = { value: string | number | boolean } | { error: string };

// Python's `\d`, `\w` and `\s` on `str`, as the inside of a character class with the `u` flag.
const PYTHON_CLASSES: ReadonlyMap<string, string> = new Map([
  ["d", String.raw`\p{Nd}`],
  ["w", String.raw`\p{L}\p{N}_`],
  ["s", String.raw`\t-\r\x1c-\x20\x85\xa0  -     　`],
]);

// What follows a `\` in a Python expression, written for JavaScript; null if it has no equal.
function escapeToJavaScript(escaped: string, inClass: boolean): string | null {
  const members = PYTHON_CLASSES.get(escaped.toLowerCase());
  if (members !== undefined) {
    const negated = escaped !== escaped.toLowerCase();
    if (inClass) {
      return negated ? null : members;
    }
    return negated ? `[^${members}]` : `[${members}]`;
  }
  if (/[bB1-9]/.test(escaped)) {
    return null;
  }
  // Python takes any escaped punctuation as itself; the `u` flag, only the syntax characters.
  const isSyntax = /[\w\\^$.*+?()[\]{}|/]/.test(escaped) || (inClass && escaped === "-");
  return isSyntax ? `\\${escaped}` : escaped;
}

// A Python expression written for JavaScript with the same meaning, or null if that cannot be
// assured: inline flags, `\b`, back references, a negated class inside a class, a `]` first in a
// class. Other Python-only syntax does not compile with the `u` flag.
function toJavaScript(pattern: string): string | null {
  if (/\(\?[A-Za-z-]|\[\^?\]/.test(pattern)) {
    return null;
  }
  const characters = [...pattern];
  let source = "";
  let inClass = false;
  for (let index = 0; index < characters.length; index += 1) {
    const character = characters[index] ?? "";
    if (character === "\\") {
      index += 1;
      const escape = escapeToJavaScript(characters[index] ?? "", inClass);
      if (escape === null) {
        return null;
      }
      source += escape;
    } else {
      source += character === "." && !inClass ? String.raw`[^\n]` : character;
      inClass = inClass ? character !== "]" : character === "[";
    }
  }
  return source;
}

// `fullmatch` of the adapter's pattern. One JavaScript cannot read the same way gives null: the
// form does not break and the backend decides.
function fullMatcher(pattern: string | null): RegExp | null {
  const source = pattern === null ? null : toJavaScript(pattern);
  if (source === null) {
    return null;
  }
  try {
    return new RegExp(`^(?:${source})$`, "u");
  } catch {
    return null;
  }
}

function readString(field: FieldSpec, matcher: RegExp | null, raw: string): Reading {
  const limit = Math.min(field.max_length ?? MAX_TEXT_LENGTH, MAX_TEXT_LENGTH);
  // Code points, as Python's `len`. The length goes first: the pattern runs on a bounded text.
  if ([...raw].length > limit) {
    return { error: SCHEMA_FIELD_ERRORS.tooLong(field.label, limit) };
  }
  if (matcher !== null && !matcher.test(raw)) {
    return { error: SCHEMA_FIELD_ERRORS.invalid(field.label) };
  }
  return { value: raw };
}

function fractionOf(text: string): string {
  return text.split(".")[1] ?? "";
}

// Exact comparison of two plain decimal texts, as integers with the same number of decimals.
function isLess(left: string, right: string): boolean {
  const places = Math.max(fractionOf(left).length, fractionOf(right).length);
  const scaled = (text: string) =>
    BigInt((text.split(".")[0] ?? "") + fractionOf(text).padEnd(places, "0"));
  return scaled(left) < scaled(right);
}

function limitError(field: FieldSpec, raw: string): string | null {
  if (field.min_value !== null && isLess(raw, String(field.min_value))) {
    return SCHEMA_FIELD_ERRORS.min(field.label, field.min_value);
  }
  if (field.max_value !== null && isLess(String(field.max_value), raw)) {
    return SCHEMA_FIELD_ERRORS.max(field.label, field.max_value);
  }
  return null;
}

function readInteger(field: FieldSpec, raw: string): Reading {
  if (!/^-?[0-9]+$/.test(raw)) {
    return { error: SCHEMA_FIELD_ERRORS.integer(field.label) };
  }
  // The backend takes a JSON number only: past this, another number would travel.
  const value = Number(BigInt(raw));
  if (!Number.isSafeInteger(value)) {
    return { error: SCHEMA_FIELD_ERRORS.tooBig(field.label) };
  }
  const error = limitError(field, raw);
  return error === null ? { value } : { error };
}

function readDecimal(field: FieldSpec, raw: string): Reading {
  if (raw.length > MAX_TEXT_LENGTH || !/^-?[0-9]+(?:\.[0-9]+)?$/.test(raw)) {
    return { error: SCHEMA_FIELD_ERRORS.decimal(field.label) };
  }
  const places = field.decimal_places ?? 0;
  if (fractionOf(raw).length > places) {
    return { error: SCHEMA_FIELD_ERRORS.places(field.label, places) };
  }
  const error = limitError(field, raw);
  // As the backend keeps it: without the zeros on the left.
  return error === null ? { value: raw.replace(/^(-?)0+(?=[0-9])/, "$1") } : { error };
}

function readerOf(field: FieldSpec): (raw: string) => Reading {
  const notAnOption: Reading = { error: SCHEMA_FIELD_ERRORS.option(field.label) };
  switch (field.type) {
    case "string": {
      const matcher = fullMatcher(field.pattern);
      return (raw) => readString(field, matcher, raw);
    }
    case "integer":
      return (raw) => readInteger(field, raw);
    case "decimal":
      return (raw) => readDecimal(field, raw);
    case "boolean":
      return (raw) => (raw === "true" || raw === "false" ? { value: raw === "true" } : notAnOption);
    case "choice":
      return (raw) => (field.choices.includes(raw) ? { value: raw } : notAnOption);
  }
}

function fieldSchema(field: FieldSpec) {
  const read = readerOf(field);
  return z
    .string({ error: SCHEMA_FIELD_ERRORS.invalid(field.label) })
    .nullish()
    .transform((raw, context) => {
      const empty = raw === undefined || raw === null || raw === "";
      if (empty && !field.required) {
        return undefined;
      }
      const reading = empty ? { error: SCHEMA_FIELD_ERRORS.required(field.label) } : read(raw);
      if ("error" in reading) {
        context.addIssue({ code: "custom", message: reading.error });
        return z.NEVER;
      }
      return reading.value;
    });
}

// One schema per section, its issues under each field's name: to be used alone
// (`zodResolver`) or as a member of the form's `z.object({ credentials: …, … })`.
export function schemaToZod(fields: readonly FieldSpec[]): z.ZodType<SchemaOutput, SchemaValues> {
  const shape = Object.fromEntries(fields.map((field) => [field.name, fieldSchema(field)]));
  return z.object(shape).transform((values) => {
    const section: SchemaOutput = {};
    for (const [name, value] of Object.entries(values)) {
      if (value !== undefined) {
        section[name] = value;
      }
    }
    return section;
  }) as z.ZodType<SchemaOutput, SchemaValues>;
}

// The values a form starts with: the saved ones, or empty. A secret always starts empty, even if
// `saved` brings a value for it (RN-INT-04: write only, never preloaded).
export function initialSchemaValues(
  fields: readonly FieldSpec[],
  saved: Readonly<Record<string, unknown>> = {},
): SchemaValues {
  return Object.fromEntries(
    fields.map(({ name, secret }) => {
      const value = secret ? undefined : saved[name];
      const isPlain = ["string", "number", "boolean"].includes(typeof value);
      return [name, isPlain ? String(value) : ""];
    }),
  );
}
