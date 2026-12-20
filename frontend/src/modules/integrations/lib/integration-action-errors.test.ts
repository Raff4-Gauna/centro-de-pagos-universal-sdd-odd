import { describe, expect, it } from "vitest";

import { ApiError, type ProblemFieldError } from "@/lib/problem";

import { ALFA } from "../components/create-integration.test-helpers";
import { refusedConnectionText } from "./connection-messages";
import { ACTION_ERROR_TEXTS as TEXTS, actionRefusalOf } from "./integration-action-errors";
import { SCHEMA_FIELD_ERRORS } from "./schema-to-zod";

// What a failed action on an integration says (RF-INT-04, RF-INT-06, design.md §6.2): fixed texts
// only, and an uncertain answer is never a failure nor a success.
const specs = ALFA.fields.credentials;

function apiError(
  status: number,
  code: string,
  extra: { fieldErrors?: ProblemFieldError[]; reason?: string } = {},
) {
  return new ApiError({
    status,
    code,
    title: "raw-title",
    detail: "raw-detail",
    requestId: null,
    fieldErrors: extra.fieldErrors ?? [],
    reason: extra.reason,
    retryAfter: null,
  });
}

const invalid = (...fieldErrors: ProblemFieldError[]) =>
  actionRefusalOf(apiError(400, "validation_error", { fieldErrors }), "replace", { specs });

describe("actionRefusalOf (RF-INT-04, RF-INT-06)", () => {
  it("test_RF_INT_04_a_credentials_field_goes_under_its_own_name", () => {
    const refused = invalid(
      { field: "credentials.client_id", code: "required", message: "raw" },
      { field: "credentials.client_id", code: "invalid", message: "raw" },
    );
    expect(refused.fields).toEqual([
      { name: "client_id", message: SCHEMA_FIELD_ERRORS.required("Número de cliente") },
    ]);
    expect(refused).toMatchObject({ final: false, uncertain: false, message: TEXTS.invalid });
  });

  it.each([
    ["too_large", "credentials", TEXTS.tooLarge],
    ["unknown_field", "other", TEXTS.schemaChanged],
    ["invalid", "credentials.undeclared", TEXTS.invalid],
    ["invalid", "configuration.client_id", TEXTS.invalid],
  ])("test_RF_INT_04_a_loose_%s_on_%s_is_said_above", (code, field, text) => {
    const refused = invalid({ field, code, message: "raw" });
    expect(refused.message).toBe(text);
    expect(refused.fields).toEqual([]);
  });

  it("test_RF_INT_06_a_taken_name_cannot_be_fixed_here", () => {
    const refused = invalid({ field: "name", code: "taken", message: "raw" });
    expect(refused).toMatchObject({ message: TEXTS.nameTaken, final: true });
  });

  it.each([
    [
      apiError(400, "connection_test_failed", { reason: "auth_invalid" }),
      refusedConnectionText("auth_invalid"),
      false,
    ],
    [apiError(409, "account_mismatch"), TEXTS.account_mismatch, false],
    [apiError(409, "account_already_connected"), TEXTS.account_already_connected, false],
    [apiError(409, "conflict"), TEXTS.conflict, false],
    [apiError(409, "pending_charges"), TEXTS.pending_charges, false],
    [apiError(409, "invalid_transition"), TEXTS.invalid_transition, true],
    [apiError(404, "organization_not_found"), "raw-title", true],
    [apiError(401, "not_authenticated"), "raw-title", true],
    [apiError(503, "organization_busy"), "raw-title", false],
  ])("test_RF_INT_04_each_code_has_its_text_%#", (error, text, final) => {
    expect(actionRefusalOf(error, "replace", { specs })).toMatchObject({
      message: text,
      final,
      uncertain: false,
    });
  });

  it.each([
    [new TypeError("raw"), "replace" as const],
    [apiError(500, "internal_error"), "reactivate" as const],
    [apiError(302, "unexpected"), "lifecycle" as const],
  ])("test_RN_INT_22_an_uncertain_answer_%#_is_neither_failed_nor_done", (error, kind) => {
    expect(actionRefusalOf(error, kind, {})).toEqual({
      message: TEXTS.uncertain[kind],
      fields: [],
      final: false,
      uncertain: true,
    });
  });

  it("test_RN_INT_22_after_an_uncertain_answer_only_a_change_of_state_is_maybe_done", () => {
    const after = { afterUncertain: true, specs };
    expect(actionRefusalOf(apiError(409, "conflict"), "replace", after)).toMatchObject({
      message: TEXTS.maybeDone.replace,
      final: true,
    });
    expect(actionRefusalOf(apiError(409, "invalid_transition"), "reactivate", after).message).toBe(
      TEXTS.maybeDone.reactivate,
    );
    expect(actionRefusalOf(apiError(409, "pending_charges"), "lifecycle", after).message).toBe(
      TEXTS.pending_charges,
    );
  });
});
