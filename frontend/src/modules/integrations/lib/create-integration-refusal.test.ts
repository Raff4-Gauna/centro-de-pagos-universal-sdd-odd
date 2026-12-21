import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/problem";

import type { Provider } from "../hooks/useProviderCatalog";
import { CONNECTION_FORM_ERRORS } from "./create-integration-form";
import { REFUSAL_TEXTS, refusalOf } from "./create-integration-refusal";
import { fieldSpec } from "./schema.test-helpers";
import { SCHEMA_FIELD_ERRORS } from "./schema-to-zod";
import { isUncertain } from "./uncertain";

const PROVIDER: Provider = {
  provider_code: "alfa",
  display_name: "Proveedor Alfa",
  environments: ["test"],
  capabilities: [],
  fields: {
    credentials: [fieldSpec({ name: "api_token", label: "Token", secret: true })],
    configuration: [fieldSpec({ name: "legend", label: "Leyenda" })],
    branch_link: [fieldSpec({ name: "area", label: "Zona" })],
  },
};

function apiError(status: number, code: string, fields: readonly [string, string][] = []) {
  return new ApiError({
    status,
    code,
    title: "Título fijo",
    detail: "raw-detail",
    requestId: null,
    fieldErrors: fields.map(([field, errorCode]) => ({
      field,
      code: errorCode,
      message: "raw-message",
    })),
  });
}
const invalid = (...fields: [string, string][]) =>
  refusalOf(apiError(400, "validation_error", fields), PROVIDER);

describe("refusalOf (design.md §6.2)", () => {
  it.each([
    ["name", "blank", CONNECTION_FORM_ERRORS.nameRequired],
    ["name", "required", CONNECTION_FORM_ERRORS.nameRequired],
    ["name", "max_length", CONNECTION_FORM_ERRORS.nameTooLong],
    ["name", "invalid", CONNECTION_FORM_ERRORS.nameInvalid],
    ["environment", "invalid", CONNECTION_FORM_ERRORS.environment],
  ])("test_RF_INT_02_%s_%s_goes_to_the_second_step", (name, code, message) => {
    const refusal = invalid([name, code]);
    expect(refusal).toEqual({
      step: "details",
      fields: [{ name, message }],
      message: null,
      final: false,
    });
  });

  it.each([
    ["credentials.api_token", "required", SCHEMA_FIELD_ERRORS.required("Token")],
    ["configuration.legend", "invalid", SCHEMA_FIELD_ERRORS.invalid("Leyenda")],
  ])("test_RN_INT_07_%s_%s_goes_to_its_field", (name, code, message) => {
    const refusal = invalid([name, code], [name, "invalid"]);
    expect(refusal).toEqual({
      step: "fields",
      fields: [{ name, message }],
      message: null,
      final: false,
    });
  });

  it.each([
    ["non_field_errors", "too_large", REFUSAL_TEXTS.tooLarge],
    ["credentials", "too_large", REFUSAL_TEXTS.tooLarge],
    ["configuration", "unknown_field", REFUSAL_TEXTS.schemaChanged],
    ["credentials.other", "unknown_field", REFUSAL_TEXTS.schemaChanged],
    ["branch_link.area", "invalid", REFUSAL_TEXTS.invalid],
    ["credentials", "invalid", REFUSAL_TEXTS.invalid],
  ])("test_Q_443_%s_%s_has_no_field_and_is_not_named", (field, code, message) => {
    expect(invalid([field, code])).toEqual({ step: "fields", fields: [], message, final: false });
  });

  it("test_RF_INT_02_an_error_without_fields_still_says_something", () => {
    expect(invalid().message).toBe(REFUSAL_TEXTS.invalid);
  });

  it("test_RF_INT_02_errors_of_two_steps_show_the_earlier_one_first", () => {
    const refusal = invalid(["credentials.api_token", "invalid"], ["name", "blank"]);
    expect(refusal.step).toBe("details");
    expect(refusal.fields.map(({ name }) => name)).toEqual(["name", "credentials.api_token"]);
  });

  it("test_RN_INT_01_a_taken_name_goes_to_its_field", () => {
    expect(refusalOf(apiError(409, "conflict"), PROVIDER)).toEqual({
      step: "details",
      fields: [{ name: "name", message: CONNECTION_FORM_ERRORS.nameTaken }],
      message: null,
      final: false,
    });
  });

  it("test_RN_INT_01_a_taken_name_after_an_unknown_outcome_is_probably_the_first_one", () => {
    expect(refusalOf(apiError(409, "conflict"), PROVIDER, true)).toEqual({
      step: "fields",
      fields: [],
      message: REFUSAL_TEXTS.probablySaved,
      final: false,
    });
    // Only `conflict` reads the previous outcome.
    expect(refusalOf(apiError(403, "forbidden"), PROVIDER, true).message).toBe(
      REFUSAL_TEXTS.forbidden,
    );
  });

  it.each([
    ["no network", new TypeError("x"), true],
    ["500", apiError(500, "internal_error"), true],
    ["504 of the BFF", apiError(504, "bff.upstream_timeout"), true],
    ["201 not of the contract", apiError(201, "unexpected_response"), true],
    ["503 busy", apiError(503, "organization_busy"), false],
    ["409 conflict", apiError(409, "conflict"), false],
    ["400", apiError(400, "validation_error"), false],
  ])("test_RF_INT_02_is_uncertain_%s", (_case, error, uncertain) => {
    expect(isUncertain(error)).toBe(uncertain);
    expect(refusalOf(error, PROVIDER).message === REFUSAL_TEXTS.uncertain).toBe(uncertain);
  });

  it.each([
    [409, "organization_suspended", REFUSAL_TEXTS.organization_suspended, true],
    [403, "forbidden", REFUSAL_TEXTS.forbidden, true],
    [404, "organization_not_found", "Título fijo", true],
    [401, "not_authenticated", "Título fijo", true],
    [429, "throttled", "Título fijo", false],
    [503, "organization_busy", "Título fijo", false],
    [500, "internal_error", REFUSAL_TEXTS.uncertain, false],
  ])("test_RF_INT_02_%s_%s_final_or_not", (status, code, message, final) => {
    const refusal = refusalOf(apiError(status, code), PROVIDER);
    expect(refusal).toMatchObject({ step: "fields", fields: [], message, final });
    expect(refusal.uncertain === true).toBe(message === REFUSAL_TEXTS.uncertain);
  });
});
