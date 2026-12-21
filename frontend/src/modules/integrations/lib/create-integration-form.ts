import type { Resolver } from "react-hook-form";
import { z } from "zod";

import { zodResolver } from "@/lib/form-resolver";
import type { components } from "@/types/api";

import type { Provider } from "../hooks/useProviderCatalog";
import {
  initialSchemaValues,
  type SchemaOutput,
  schemaToZod,
  type SchemaValues,
} from "./schema-to-zod";

// The form of "Conectar proveedor" (RF-INT-02, design.md §3.9, §4.1) as a zod schema (07 §3.3): the
// name and the environment, plus the two sections the adapter declares. It answers as the backend
// would, so the person sees the mistake at once; the backend validates again. The values live only
// in the form of the open dialog: never preloaded, and dropped when it closes (RN-INT-04).
export type Environment = components["schemas"]["EnvironmentEnum"];
export type ConnectionValues = {
  name: string;
  environment: string;
  credentials: SchemaValues;
  configuration: SchemaValues;
};
export type ConnectionOutput = {
  name: string;
  environment: Environment;
  credentials: SchemaOutput;
  configuration: SchemaOutput;
};

export const NAME_MAX_LENGTH = 120;

export const CONNECTION_FORM_ERRORS = {
  nameRequired: "El nombre es obligatorio.",
  nameTooLong: `Como máximo ${NAME_MAX_LENGTH} caracteres.`,
  nameInvalid: "El nombre tiene caracteres que no se aceptan.",
  nameTaken: "Ya hay una integración activa con ese nombre. Elegí otro.",
  environment: "Elegí un ambiente de la lista.",
} as const;

export const EMPTY_CONNECTION: ConnectionValues = {
  name: "",
  environment: "",
  credentials: {},
  configuration: {},
};

// What the form starts with once the provider is picked: the name already typed, the environment
// only if there is nothing to choose, and empty sections.
export function connectionValuesFor(provider: Provider, name: string): ConnectionValues {
  const { environments, fields } = provider;
  return {
    name,
    environment: environments.length === 1 ? environments[0]! : "",
    credentials: initialSchemaValues(fields.credentials),
    configuration: initialSchemaValues(fields.configuration),
  };
}

// The name of an integration, when it is connected and when it is edited.
export const nameSchema = z
  .string()
  .trim()
  .min(1, CONNECTION_FORM_ERRORS.nameRequired)
  // Code points, as Python's `len`.
  .refine((name) => [...name].length <= NAME_MAX_LENGTH, CONNECTION_FORM_ERRORS.nameTooLong);

export function connectionSchema(provider: Provider | null) {
  const environments: readonly string[] = provider?.environments ?? [];
  return z.object({
    name: nameSchema,
    environment: z.string().refine((value): value is Environment => environments.includes(value), {
      error: CONNECTION_FORM_ERRORS.environment,
    }),
    credentials: schemaToZod(provider?.fields.credentials ?? []),
    configuration: schemaToZod(provider?.fields.configuration ?? []),
  }) satisfies z.ZodType<ConnectionOutput, ConnectionValues>;
}

export function connectionResolver(
  provider: Provider | null,
): Resolver<ConnectionValues, unknown, ConnectionOutput> {
  return zodResolver(connectionSchema(provider));
}
