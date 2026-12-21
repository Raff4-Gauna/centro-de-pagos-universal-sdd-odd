import type { Resolver } from "react-hook-form";
import { z } from "zod";

import { zodResolver } from "@/lib/form-resolver";

import type { Integration } from "../hooks/useIntegrations";
import { nameSchema } from "./create-integration-form";
import {
  type FieldSpec,
  initialSchemaValues,
  type SchemaOutput,
  schemaToZod,
  type SchemaValues,
} from "./schema-to-zod";

// The form of "Editar" (RF-INT-04, design.md §6.1): the name and the configuration, starting with
// what is saved. Only the part the person changed is checked and sent: `configuration` replaces the
// whole saved one, so it always goes complete, and an untouched one is left out. That way a saved
// value the provider no longer takes does not stop a change of name.
export type Saved = Readonly<{ name: string; configuration: Readonly<Record<string, unknown>> }>;
export type EditValues = { name: string; configuration: SchemaValues };
export type EditChanges = { name?: string; configuration?: SchemaOutput };

// Null without `management`: who reads the summary sees no configuration (RN-INT-20).
export function savedOf({ name, management }: Integration): Saved | null {
  return management === undefined ? null : { name, configuration: management.configuration };
}

export function editValues({ name, configuration }: Saved, specs: readonly FieldSpec[]) {
  return { name, configuration: initialSchemaValues(specs, configuration) } satisfies EditValues;
}

// The saved data the schema does not declare: saving the configuration erases it, because sending it
// back is refused (`unknown_field`).
export function undeclaredKeys(saved: Saved, specs: readonly FieldSpec[]): string[] {
  return Object.keys(saved.configuration).filter((key) => !specs.some(({ name }) => name === key));
}

const sameText = (one: unknown, other: unknown) => (one ?? "") === (other ?? "");

export function editResolver(
  saved: Saved,
  specs: readonly FieldSpec[],
): Resolver<EditValues, unknown, EditChanges> {
  const start = editValues(saved, specs);
  return (values, context, options) => {
    const touched = specs.some(
      ({ name }) => !sameText(values.configuration?.[name], start.configuration[name]),
    );
    const shape = {
      ...(values.name === start.name ? {} : { name: nameSchema }),
      ...(touched ? { configuration: schemaToZod(specs) } : {}),
    };
    const schema = z.object(shape) as unknown as z.ZodType<EditChanges, EditValues>;
    return zodResolver<EditValues, EditChanges>(schema)(values, context, options as never);
  };
}

function sameConfiguration(one: Saved["configuration"], other: Saved["configuration"]): boolean {
  const names = new Set([...Object.keys(one), ...Object.keys(other)]);
  return [...names].every((name) => Object.is(one[name], other[name]));
}

// Whether sending `changes` would write over something saved since the form read it. What is
// already saved as it is sent (an earlier try that went through) writes over nothing.
export function wouldOverwrite(base: Saved, now: Saved, changes: EditChanges): boolean {
  const { name, configuration } = changes;
  return (
    (name !== undefined && now.name !== base.name && now.name !== name) ||
    (configuration !== undefined &&
      !sameConfiguration(now.configuration, base.configuration) &&
      !sameConfiguration(now.configuration, configuration))
  );
}

export type Rebased = Readonly<{
  values: EditValues;
  // The fields the person changed whose saved value is now another one: `name`, or the field's name
  // in the schema.
  nameClash: boolean;
  clashes: readonly FieldSpec[];
}>;

// The same form over what is saved now: what the person did not touch follows it, what they did
// stays theirs.
export function rebase(
  values: EditValues,
  base: Saved,
  now: Saved,
  specs: readonly FieldSpec[],
): Rebased {
  const before = editValues(base, specs);
  const after = editValues(now, specs);
  const clash = (mine: unknown, old: unknown, current: unknown) =>
    !sameText(mine, old) && !sameText(old, current) && !sameText(mine, current);
  const configuration = { ...after.configuration };
  const clashes: FieldSpec[] = [];
  for (const spec of specs) {
    const mine = values.configuration[spec.name];
    const old = before.configuration[spec.name];
    if (!sameText(mine, old)) {
      configuration[spec.name] = mine ?? "";
    }
    if (clash(mine, old, after.configuration[spec.name])) {
      clashes.push(spec);
    }
  }
  return {
    values: { name: values.name === before.name ? after.name : values.name, configuration },
    nameClash: clash(values.name, before.name, after.name),
    clashes,
  };
}
