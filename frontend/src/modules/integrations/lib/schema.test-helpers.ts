import type { FieldSpec } from "./schema-to-zod";

// A field as `GET /api/integration-providers/` sends it: required text unless the test says else.
export function fieldSpec(changes: Partial<FieldSpec> = {}): FieldSpec {
  return {
    name: "field",
    type: "string",
    label: "Campo",
    required: true,
    secret: false,
    help_text: "",
    pattern: null,
    max_length: null,
    choices: [],
    min_value: null,
    max_value: null,
    decimal_places: null,
    ...changes,
  };
}
