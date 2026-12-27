import { describe, expect, it } from "vitest";

import { ApiError, type ProblemFieldError } from "@/lib/problem";

import { LINK_ERROR_TEXTS as TEXTS, linkRefusalOf, lookupErrorText } from "./branch-link-errors";
import { connectionReasonText } from "./connection-messages";
import {
  FIELD_DATA_OUTDATED_TEXT,
  PROVIDER_NOT_REGISTERED_TEXT,
} from "./integration-action-errors";
import { fieldSpec } from "./schema.test-helpers";

// What a failed request about a link says (RF-INT-10, design.md §4.6, §6.1, §6.2): fixed texts.
const specs = [fieldSpec({ name: "area", label: "Zona" })];
type Extra = { fieldErrors?: ProblemFieldError[]; reason?: string; retryAfter?: number | null };
const apiError = (status: number, code: string, extra: Extra = {}) =>
  new ApiError({ status, code, title: "fixed-title", detail: "raw", requestId: null, ...extra });
const createRefusal = (error: unknown) => linkRefusalOf(error, "create", { specs });
const invalid = (field: string, code: string) =>
  createRefusal(
    apiError(400, "validation_error", { fieldErrors: [{ field, code, message: "raw" }] }),
  );

describe("linkRefusalOf (RF-INT-10, RN-INT-23)", () => {
  it.each([
    "auth_invalid",
    "provider_validation",
    "provider_rejected",
    "provider_not_found",
    "too_many_resources",
  ] as const)("test_RN_INT_23_provider_rejected_%s_has_its_text", (reason) => {
    const refused = createRefusal(apiError(409, "provider_rejected", { reason }));
    expect(refused.message).toBe(`${TEXTS.rejected[reason]} ${TEXTS.notSaved}`);
    expect(refused.message).not.toContain(reason);
    expect(refused.final).toBe(false);
  });

  it("test_Q_438_too_many_stores_does_not_send_to_a_reference_by_hand", () => {
    expect(TEXTS.rejected.too_many_resources).not.toMatch(/a mano/);
  });

  it.each(["brand_new", "toString", undefined])(
    "test_RN_INT_23_an_unknown_reason_%s_is_not_shown",
    (reason) => {
      expect(createRefusal(apiError(409, "provider_rejected", { reason })).message).toBe(
        `${TEXTS.rejectedUnknown} ${TEXTS.notSaved}`,
      );
      expect(createRefusal(apiError(409, "resource_inactive", { reason }))).toMatchObject({
        message: TEXTS.inactiveUnknown,
        final: true,
      });
    },
  );

  it.each([
    [apiError(403, "forbidden"), TEXTS.forbidden, true],
    [apiError(409, "organization_suspended"), TEXTS.organization_suspended, true],
    [apiError(404, "not_found"), TEXTS.not_found, true],
    [apiError(409, "capability_not_supported"), TEXTS.modeGone, true],
    [apiError(409, "conflict"), TEXTS.conflict, false],
    [apiError(409, "invalid_transition"), TEXTS.invalid_transition, true],
    [apiError(503, "organization_busy"), "fixed-title", false],
    [apiError(401, "not_authenticated"), "fixed-title", true],
  ])("test_RF_INT_10_each_code_has_its_text_%#", (error, message, final) => {
    expect(createRefusal(error)).toMatchObject({ message, final, uncertain: false });
  });

  it("test_RN_INT_23_provider_unavailable_says_nothing_was_saved", () => {
    // The contract assures it, so it is no uncertain answer (design.md §4.6).
    expect(createRefusal(apiError(503, "provider_unavailable"))).toMatchObject({
      message: TEXTS.provider_unavailable,
      final: false,
      uncertain: false,
    });
  });

  it.each([
    ["store_mode", "not_available", TEXTS.modeGone, true],
    ["branch_id", "invalid", TEXTS.branchName, true],
    ["data", "too_large", TEXTS.tooLarge, false],
    ["data.gone", "unknown_field", TEXTS.schemaChanged, true],
    ["data.gone", "required", TEXTS.invalid, false],
  ])("test_Q_441_an_error_of_%s_%s_is_said_above", (field, code, message, final) => {
    expect(invalid(field, code)).toMatchObject({ message, final, fields: [] });
  });

  it("test_RN_INT_23_the_fields_of_the_form_get_their_message", () => {
    expect(invalid("store_ref", "invalid").fields).toEqual([
      { name: "store_ref", message: TEXTS.reference },
    ]);
    expect(invalid("data.area", "required").fields).toEqual([
      { name: "data.area", message: 'Completá "Zona".' },
    ]);
    expect(invalid("configuration.area", "required").fields).toEqual([]);
  });

  it("test_RF_INT_10_after_an_uncertain_answer_only_a_change_of_state_is_maybe_done", () => {
    const after = { specs, afterUncertain: true };
    expect(linkRefusalOf(apiError(500, "x"), "lifecycle", {})).toEqual({
      message: TEXTS.uncertain.lifecycle,
      fields: [],
      final: false,
      uncertain: true,
    });
    expect(linkRefusalOf(apiError(409, "conflict"), "create", after)).toMatchObject({
      message: TEXTS.maybeDone.create,
      final: true,
    });
    expect(linkRefusalOf(apiError(409, "invalid_transition"), "lifecycle", after)).toMatchObject({
      message: TEXTS.maybeDone.lifecycle,
      final: true,
    });
    expect(linkRefusalOf(apiError(404, "not_found"), "create", after).message).toBe(
      TEXTS.not_found,
    );
  });
});

describe("lookupErrorText (Q-444, design.md §6.1)", () => {
  it.each([
    [
      apiError(429, "throttled", { retryAfter: 1 }),
      "Se pidió muchas veces la lista de esta integración. Esperá 1 segundo antes de volver a buscar.",
    ],
    [
      apiError(429, "throttled", { retryAfter: null }),
      "Se pidió muchas veces la lista de esta integración. Esperá unos segundos antes de volver a buscar.",
    ],
    [apiError(409, "provider_rejected", { reason: "auth_invalid" }), TEXTS.rejected.auth_invalid],
    [
      apiError(409, "provider_rejected", { reason: "too_many_resources" }),
      connectionReasonText("too_many_resources"),
    ],
    [apiError(409, "provider_rejected", { reason: "unheard_of" }), TEXTS.rejectedUnknown],
    [apiError(409, "provider_rejected"), TEXTS.rejectedUnknown],
    [apiError(409, "integration_without_credentials"), TEXTS.inactive.integration_inactive],
    [apiError(409, "capability_not_supported"), TEXTS.modeGone],
    [apiError(503, "provider_unavailable"), TEXTS.lookupUnavailable],
    [apiError(403, "forbidden"), TEXTS.lookupForbidden],
    [apiError(500, "internal_error"), TEXTS.lookup],
    [new TypeError("raw"), TEXTS.lookup],
  ])("test_Q_444_each_failure_of_the_list_has_its_text_%#", (error, text) => {
    expect(lookupErrorText(error, TEXTS)).toBe(text);
  });
});

describe("field_data_outdated (AC-INT-49, Q-457 a))", () => {
  it("test_AC_INT_49_branch_link_create_and_store_lookup_show_field_data_outdated_text", () => {
    const outdated = apiError(409, "field_data_outdated");
    // Creating and importing are the same request: repeating it gives the same until editing.
    for (const afterUncertain of [false, true]) {
      expect(linkRefusalOf(outdated, "create", { afterUncertain, specs })).toEqual({
        message: FIELD_DATA_OUTDATED_TEXT,
        fields: [],
        final: true,
        uncertain: false,
      });
    }
    expect(lookupErrorText(outdated, TEXTS)).toBe(FIELD_DATA_OUTDATED_TEXT);
  });
});

describe("provider_not_registered (AC-INT-51, Q-422 a))", () => {
  it("test_AC_INT_51_branch_link_create_and_store_lookup_show_provider_not_registered_text", () => {
    const gone = apiError(409, "provider_not_registered");
    // Every mode is the same request: repeating it gives the same while the provider is gone.
    for (const afterUncertain of [false, true]) {
      expect(linkRefusalOf(gone, "create", { afterUncertain, specs })).toEqual({
        message: PROVIDER_NOT_REGISTERED_TEXT,
        fields: [],
        final: true,
        uncertain: false,
      });
    }
    expect(lookupErrorText(gone, TEXTS)).toBe(PROVIDER_NOT_REGISTERED_TEXT);
  });
});
