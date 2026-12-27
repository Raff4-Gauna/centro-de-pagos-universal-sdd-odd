import { describe, expect, it } from "vitest";

import { ApiError, type ProblemFieldError } from "@/lib/problem";

import { CONNECTION_FORM_ERRORS } from "./create-integration-form";
import { EDIT_ERROR_TEXTS as TEXTS, editRefusalOf } from "./edit-integration-errors";
import { ACTION_ERROR_TEXTS, PROVIDER_NOT_REGISTERED_TEXT } from "./integration-action-errors";
import { SCHEMA_FIELD_ERRORS } from "./schema-to-zod";
import { fieldSpec } from "./schema.test-helpers";

// What a failed edit says (RF-INT-04, design.md §6.2): fixed texts only.
const specs = [fieldSpec({ name: "legend", label: "Leyenda" })];
const apiError = (status: number, code: string, fieldErrors: ProblemFieldError[] = []) =>
  new ApiError({ status, code, title: "fixed-title", detail: "raw", requestId: null, fieldErrors });
const refusedWith = (field: string, code: string) =>
  editRefusalOf(apiError(400, "validation_error", [{ field, code, message: "raw" }]), specs);

describe("editRefusalOf (RF-INT-04)", () => {
  it.each([
    ["name", "blank", CONNECTION_FORM_ERRORS.nameRequired],
    ["name", "max_length", CONNECTION_FORM_ERRORS.nameTooLong],
    ["name", "invalid", CONNECTION_FORM_ERRORS.nameInvalid],
    ["configuration.legend", "required", SCHEMA_FIELD_ERRORS.required("Leyenda")],
    ["configuration.legend", "invalid", SCHEMA_FIELD_ERRORS.invalid("Leyenda")],
  ])("test_RF_INT_04_%s_%s_goes_under_its_field", (field, code, message) => {
    expect(refusedWith(field, code)).toEqual({
      message: TEXTS.notSaved,
      fields: [{ name: field, message }],
      final: false,
      uncertain: false,
    });
  });

  it.each([
    ["configuration", "too_large", ACTION_ERROR_TEXTS.tooLarge],
    ["configuration.other", "unknown_field", ACTION_ERROR_TEXTS.schemaChanged],
    ["configuration.other", "invalid", TEXTS.invalid],
    ["credentials.legend", "invalid", TEXTS.invalid],
  ])("test_RF_INT_04_%s_%s_has_no_field", (field, code, message) => {
    expect(refusedWith(field, code)).toMatchObject({ message, fields: [], final: false });
  });

  it("test_RF_INT_04_busy_is_not_uncertain_and_may_be_tried_again", () => {
    expect(editRefusalOf(apiError(503, "organization_busy"), specs)).toEqual({
      message: "fixed-title",
      fields: [],
      final: false,
      uncertain: false,
    });
  });

  it("test_AC_INT_51_edit_refusal_provider_not_registered_only_closes", () => {
    // Only with `configuration` (AC-INT-51): the dialog shows the text and only lets close.
    expect(editRefusalOf(apiError(409, "provider_not_registered"), specs)).toEqual({
      message: PROVIDER_NOT_REGISTERED_TEXT,
      fields: [],
      final: true,
      uncertain: false,
    });
  });

  it.each([new TypeError("network"), apiError(504, "x"), apiError(200, "x")])(
    "test_RF_INT_04_%s_is_uncertain",
    (error) => {
      expect(editRefusalOf(error, specs)).toMatchObject({
        message: TEXTS.uncertain,
        uncertain: true,
      });
    },
  );
});
