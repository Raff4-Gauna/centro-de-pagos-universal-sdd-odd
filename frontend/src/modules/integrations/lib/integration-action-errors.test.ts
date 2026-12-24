import { describe, expect, it } from "vitest";

import { ApiError, type ProblemFieldError } from "@/lib/problem";

import { ALFA } from "../components/create-integration.test-helpers";
import { LINK_ERROR_TEXTS, linkRefusalOf, lookupErrorText } from "./branch-link-errors";
import { POS_LOOKUP_TEXTS, registerRefusalOf } from "./cash-register-errors";
import { refusedConnectionText, testErrorText } from "./connection-messages";
import {
  ACTION_ERROR_TEXTS as TEXTS,
  actionRefusalOf,
  FIELD_DATA_OUTDATED_TEXT,
} from "./integration-action-errors";
import { SCHEMA_FIELD_ERRORS } from "./schema-to-zod";
import { isUncertain } from "./uncertain";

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

// `409 field_data_outdated` (AC-INT-49, Q-457 a), design.md §3.9): one text of the UI's own, the
// same on every screen, that says where the way out is and never offers to repeat.
describe("field_data_outdated (AC-INT-49, Q-457 a))", () => {
  const outdated = () => apiError(409, "field_data_outdated");

  it.each(["replace", "reactivate"] as const)(
    "test_AC_INT_49_credentials_refusal_field_data_outdated_clears_and_only_closes_%s",
    (kind) => {
      for (const afterUncertain of [false, true]) {
        // `final`: the dialog empties the form and only lets close (CredentialsDialog).
        expect(actionRefusalOf(outdated(), kind, { afterUncertain, specs })).toEqual({
          message: FIELD_DATA_OUTDATED_TEXT,
          fields: [],
          final: true,
          uncertain: false,
        });
      }
    },
  );

  it("test_Q_457_field_data_outdated_is_not_uncertain", () => {
    const error = outdated();
    expect(isUncertain(error)).toBe(false);
    const refusals = [
      actionRefusalOf(error, "replace", { afterUncertain: true }),
      linkRefusalOf(error, "create", { afterUncertain: true }),
      registerRefusalOf(error, "create", { mode: "import", afterUncertain: true }),
    ];
    for (const refused of refusals) {
      expect(refused).toMatchObject({ uncertain: false, final: true });
      expect(refused.message).toBe(FIELD_DATA_OUTDATED_TEXT);
    }
    const lookups = [LINK_ERROR_TEXTS, POS_LOOKUP_TEXTS].map((texts) =>
      lookupErrorText(error, texts),
    );
    for (const text of [testErrorText(error), ...lookups]) {
      expect(text).toBe(FIELD_DATA_OUTDATED_TEXT);
    }
  });

  it("test_Q_457_text_names_no_field", () => {
    const text = FIELD_DATA_OUTDATED_TEXT;
    // Two sentences: what happened, and where the way out is (the detail's "Editar", then the
    // credentials), without fields, sections, versions or the answer's own words.
    expect(text.split(". ")).toHaveLength(2);
    expect(text).toMatch(/^Los datos guardados de esta integración no son compatibles/);
    expect(text).toMatch(/detalle de la integración.*«Editar».*reemplazá sus credenciales\.$/);
    expect(text).not.toMatch(/[a-z]+_[a-z]+|configuration|credentials|public|versión \d|raw-/);
    expect(text).not.toMatch(/mercado|payway|clover/i);
    expect(text).not.toMatch(/intent|probá de nuevo|reintent/i);
    for (const { name, label } of specs) {
      expect(text).not.toContain(name);
      expect(text).not.toContain(label);
    }
  });
});
