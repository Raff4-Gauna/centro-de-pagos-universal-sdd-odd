import { describe, expect, it } from "vitest";

import { ApiError, type ProblemFieldError } from "@/lib/problem";

import { lookupErrorText } from "./branch-link-errors";
import {
  POS_LOOKUP_TEXTS,
  REGISTER_ERROR_TEXTS as TEXTS,
  registerRefusalOf,
} from "./cash-register-errors";
import { connectionReasonText } from "./connection-messages";
import {
  FIELD_DATA_OUTDATED_TEXT,
  PROVIDER_NOT_REGISTERED_TEXT,
} from "./integration-action-errors";

// What a failed request about a cash register says (RF-INT-09, design.md §4.6, §6.1, §6.2).
type Extra = { fieldErrors?: ProblemFieldError[]; reason?: string; retryAfter?: number | null };
const apiError = (status: number, code: string, extra: Extra = {}) =>
  new ApiError({ status, code, title: "fixed-title", detail: "raw", requestId: null, ...extra });
const creating = (error: unknown) => registerRefusalOf(error, "create");
const invalid = (field: string, code: string) =>
  apiError(400, "validation_error", { fieldErrors: [{ field, code, message: "raw" }] });

describe("registerRefusalOf (RF-INT-09, design.md §6.2)", () => {
  it.each([
    "auth_invalid",
    "provider_validation",
    "provider_rejected",
    "provider_not_found",
    "too_many_resources",
    "pos_store_mismatch",
  ] as const)("test_RN_INT_12_provider_rejected_%s_has_its_text", (reason) => {
    const refused = creating(apiError(409, "provider_rejected", { reason }));
    expect(refused.message).toBe(`${TEXTS.rejected[reason]} ${TEXTS.notSaved}`);
    expect(refused.message).not.toMatch(/a mano/);
    expect(refused.final).toBe(false);
  });

  it("test_RN_INT_12_too_many_does_not_offer_what_may_have_been_tried", () => {
    // It can answer a "create" too: "you can create one" would be false there.
    expect(TEXTS.rejected.too_many_resources).not.toMatch(/crear/i);
  });

  it.each(["brand_new", "toString", undefined])(
    "test_RN_INT_12_an_unknown_reason_%s_is_not_shown",
    (reason) => {
      expect(creating(apiError(409, "provider_rejected", { reason })).message).toBe(
        `${TEXTS.rejectedUnknown} ${TEXTS.notSaved}`,
      );
      expect(creating(apiError(409, "resource_inactive", { reason }))).toMatchObject({
        message: TEXTS.inactiveUnknown,
        final: true,
      });
      expect(creating(apiError(409, "branch_link_required", { reason }))).toMatchObject({
        message: TEXTS.linkRequired,
        final: true,
      });
    },
  );

  it.each(["integration_inactive", "branch_inactive"] as const)(
    "test_AC_INT_46_resource_inactive_%s_has_its_text",
    (reason) => {
      const refused = creating(apiError(409, "resource_inactive", { reason }));
      expect(refused).toMatchObject({ message: TEXTS.inactive[reason], final: true });
    },
  );

  it.each([
    ["name", "required", TEXTS.nameInvalid],
    ["name", "max_length", TEXTS.nameInvalid],
    ["provider_ref", "invalid", TEXTS.reference],
  ])("test_RF_INT_09_%s_%s_is_said_under_its_field", (name, code, message) => {
    const refused = creating(invalid(name, code));
    expect(refused).toMatchObject({ fields: [{ name, message }], final: false });
  });

  it("test_Q_441_the_name_rule_is_the_backends", () => {
    expect(TEXTS.nameInvalid).toContain("algún carácter visible");
    expect(TEXTS.nameInvalid).not.toMatch(/letra|número/);
  });

  it("test_RF_INT_09_a_field_the_form_does_not_have_is_said_above", () => {
    const refused = creating(invalid("other", "unknown_field"));
    expect(refused).toMatchObject({ message: TEXTS.invalid, fields: [] });
  });

  it.each([
    [403, "forbidden", TEXTS.forbidden, true],
    [409, "organization_suspended", TEXTS.organization_suspended, true],
    [404, "not_found", TEXTS.not_found, true],
    [409, "capability_not_supported", TEXTS.modeGone, true],
    [503, "provider_unavailable", TEXTS.provider_unavailable, false],
    [503, "organization_busy", "fixed-title", false],
    [401, "not_authenticated", "fixed-title", true],
  ])("test_RF_INT_09_%s_%s_has_its_text", (status, code, message, final) => {
    // `provider_unavailable`: the contract assures that nothing was saved.
    const refused = creating(apiError(status, code));
    expect(refused).toEqual({ message, fields: [], final, uncertain: false });
  });

  it.each([
    ["no_answer", new TypeError("raw")],
    ["a_5xx", apiError(504, "bff.upstream_timeout")],
    ["another_2xx", apiError(201, "client.unexpected_response")],
  ])("test_RF_INT_09_%s_is_neither_done_nor_failed", (_case, error) => {
    for (const kind of ["create", "update", "lifecycle"] as const) {
      const message = TEXTS.uncertain[kind];
      const refused = registerRefusalOf(error, kind);
      expect(refused).toMatchObject({ message, uncertain: true, final: false });
    }
  });

  it("test_RF_INT_09_a_conflict_renaming_is_the_name_also_after_an_unknown_outcome", () => {
    // The same name sent again never collides with itself: the other register has it.
    const conflict = apiError(409, "conflict");
    const refused = registerRefusalOf(conflict, "update", { afterUncertain: true });
    expect(refused.fields).toEqual([{ name: "name", message: TEXTS.nameTaken }]);
    expect(refused.final).toBe(false);
  });

  it.each(["create", "import", "manual"] as const)(
    "test_RF_INT_09_the_conflict_of_%s_covers_the_renamed_and_the_inactive",
    (mode) => {
      const refused = registerRefusalOf(apiError(409, "conflict"), "create", { mode });
      expect(refused.message).toBe(TEXTS.conflict[mode]);
      expect(refused.message).toMatch(/inactiva/);
      expect(refused.message).toMatch(/cambiado de nombre/);
    },
  );
});

describe("lookupErrorText with POS_LOOKUP_TEXTS (Q-444, Q-446, design.md §6.1)", () => {
  it.each([
    ["429", apiError(429, "throttled", { retryAfter: 9 }), TEXTS.wait(9)],
    ["403", apiError(403, "forbidden"), TEXTS.lookupForbidden],
    ["503", apiError(503, "provider_unavailable"), TEXTS.lookupUnavailable],
    ["500", apiError(500, "internal_error"), TEXTS.lookup],
    ["no_answer", new TypeError("raw"), TEXTS.lookup],
    ["mode", apiError(409, "capability_not_supported"), TEXTS.modeGone],
    [
      "disconnected",
      apiError(409, "integration_without_credentials"),
      TEXTS.inactive.integration_inactive,
    ],
    [
      "too_many",
      apiError(409, "provider_rejected", { reason: "too_many_resources" }),
      connectionReasonText("too_many_resources"),
    ],
    [
      "credentials",
      apiError(409, "provider_rejected", { reason: "auth_invalid" }),
      TEXTS.rejected.auth_invalid,
    ],
    [
      "pos_store_mismatch",
      apiError(409, "provider_rejected", { reason: "pos_store_mismatch" }),
      TEXTS.rejected.pos_store_mismatch,
    ],
    [
      "unknown_reason",
      apiError(409, "provider_rejected", { reason: "unheard_of" }),
      TEXTS.rejectedUnknown,
    ],
    ["no_reason", apiError(409, "provider_rejected"), TEXTS.rejectedUnknown],
  ])("test_Q_444_%s_has_its_text", (_case, error, text) => {
    expect(lookupErrorText(error, POS_LOOKUP_TEXTS)).toBe(text);
  });
});

describe("field_data_outdated (AC-INT-49, Q-457 a))", () => {
  it("test_AC_INT_49_cash_register_create_and_pos_lookup_show_field_data_outdated_text", () => {
    const outdated = apiError(409, "field_data_outdated");
    for (const mode of ["create", "import"] as const) {
      for (const afterUncertain of [false, true]) {
        expect(registerRefusalOf(outdated, "create", { mode, afterUncertain })).toEqual({
          message: FIELD_DATA_OUTDATED_TEXT,
          fields: [],
          final: true,
          uncertain: false,
        });
      }
    }
    expect(lookupErrorText(outdated, POS_LOOKUP_TEXTS)).toBe(FIELD_DATA_OUTDATED_TEXT);
  });
});

describe("provider_not_registered (AC-INT-51, Q-422 a))", () => {
  it("test_AC_INT_51_cash_register_create_and_pos_lookup_show_provider_not_registered_text", () => {
    const gone = apiError(409, "provider_not_registered");
    for (const mode of ["create", "import", "manual"] as const) {
      for (const afterUncertain of [false, true]) {
        expect(registerRefusalOf(gone, "create", { mode, afterUncertain })).toEqual({
          message: PROVIDER_NOT_REGISTERED_TEXT,
          fields: [],
          final: true,
          uncertain: false,
        });
      }
    }
    expect(lookupErrorText(gone, POS_LOOKUP_TEXTS)).toBe(PROVIDER_NOT_REGISTERED_TEXT);
  });
});
