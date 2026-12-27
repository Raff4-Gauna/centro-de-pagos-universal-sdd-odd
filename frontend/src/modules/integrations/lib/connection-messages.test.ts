import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/problem";

import {
  connectionReasonText,
  FIELD_DATA_OUTDATED_TEXT,
  PROVIDER_NOT_REGISTERED_TEXT,
  refusedConnectionText,
  testErrorText,
  untestedConnectionText,
} from "./connection-messages";

// Every `reason` that can reach the person (design.md §4.2, §6.2; SPEC-03 design.md §3.7, §11.4):
// the closed ones of `connection_test_failed` and `provider_rejected`, and the engine's that a
// test stores as `connection_reason`.
const REFUSED = ["auth_invalid", "provider_validation", "provider_rejected", "provider_not_found"];
const OPERATION = [...REFUSED, "too_many_resources", "pos_store_mismatch"];
const STORED = [
  ...REFUSED,
  "provider_auth_error",
  "provider_unavailable",
  "timeout",
  "connection_failed",
  "provider_rate_limited",
  "response_unreadable",
  "invalid_provider_response",
  "provider_unknown",
  "adapter_error",
  "account_mismatch",
  "account_already_connected",
];
const UNKNOWN = connectionReasonText("raw-new-reason");

function apiError(status: number, code: string, retryAfter: number | null = null) {
  return new ApiError({
    status,
    code,
    title: "Título fijo",
    detail: "raw-detail",
    requestId: null,
    retryAfter,
  });
}

describe("connection messages (design.md §3.9, §6.2)", () => {
  it.each([...new Set([...STORED, ...OPERATION])])(
    "test_RN_INT_10_reason_%s_has_its_text_and_is_not_shown",
    (reason) => {
      const text = connectionReasonText(reason);
      expect(text).toMatch(/\.$/);
      expect(text).not.toContain(reason);
      expect(text).not.toMatch(/mercado|payway|clover/i);
      expect(text).not.toBe(UNKNOWN);
    },
  );

  it.each(["raw-new-reason", "constructor", null])(
    "test_RN_INT_10_an_unlisted_reason_%s_reads_as_not_understood",
    (reason) => {
      expect(connectionReasonText(reason)).toBe(UNKNOWN);
      expect(UNKNOWN).not.toContain("raw-");
    },
  );

  it.each(REFUSED)("test_RN_INT_22_a_refused_save_says_nothing_was_saved_%s", (reason) => {
    expect(refusedConnectionText(reason)).toBe(
      `${connectionReasonText(reason)} No se guardó nada.`,
    );
  });

  it.each([...STORED, "raw-new-reason", null])(
    "test_RN_INT_22_saved_without_a_test_only_says_what_happened_%s",
    (reason) => {
      // What to do is said once, by the screen that saved it ("No la cargues de nuevo").
      const text = untestedConnectionText(reason);
      expect(text).toMatch(/\.$/);
      expect(text).not.toMatch(/probá|revisá|cargá|intent|esperá/i);
      expect(text).not.toContain(reason ?? "raw-");
    },
  );

  it("test_RN_INT_22_saved_without_a_test_tells_the_reasons_apart", () => {
    expect(untestedConnectionText("timeout")).toMatch(/no respondió/);
    expect(untestedConnectionText("provider_rate_limited")).toMatch(/demasiadas consultas/);
    expect(untestedConnectionText("provider_unknown")).toMatch(/no pudimos interpretar/);
  });

  it("test_Q_438_too_many_resources_does_not_send_to_a_reference_by_hand", () => {
    const text = connectionReasonText("too_many_resources");
    expect(text).not.toMatch(/a mano|referencia/i);
    expect(text).toMatch(/crear/);
  });

  it("test_RN_INT_19_an_account_already_connected_does_not_say_where", () => {
    const text = connectionReasonText("account_already_connected");
    expect(text).toContain("Esa cuenta ya está conectada en el Hub");
    expect(text).not.toMatch(/empresa|organización/i);
  });

  it.each([
    [409, "account_mismatch", connectionReasonText("account_mismatch")],
    [409, "account_already_connected", connectionReasonText("account_already_connected")],
    [409, "conflict", /credenciales cambiaron.*Probá de nuevo/],
    [409, "invalid_transition", /desconectada/],
    [409, "organization_suspended", /suspendida/],
    [403, "forbidden", /No tenés permiso/],
    [503, "organization_busy", "Título fijo"],
    [404, "not_found", "Título fijo"],
    [504, "bff.upstream_timeout", /No pudimos saber/],
    [0, "client.network_error", /No pudimos saber/],
  ])("test_RF_INT_05_%s_%s_has_its_text", (status, code, text) => {
    const shown = testErrorText(apiError(status, code));
    expect(shown).toMatch(text);
    expect(shown).not.toContain("raw-");
  });

  it.each([
    [42, "Esperá 42 segundos"],
    [1, "Esperá 1 segundo "],
    [null, "Esperá unos segundos"],
  ])("test_RNF_INT_08_429_says_how_long_to_wait_%s", (seconds, text) => {
    expect(testErrorText(apiError(429, "throttled", seconds))).toContain(text);
  });

  it("test_RF_INT_05_anything_that_is_not_an_answer_is_an_unknown_result", () => {
    expect(testErrorText(new SyntaxError("raw-html"))).toMatch(/No pudimos saber/);
  });

  it("test_AC_INT_49_connection_test_shows_field_data_outdated_text", () => {
    expect(testErrorText(apiError(409, "field_data_outdated"))).toBe(FIELD_DATA_OUTDATED_TEXT);
  });

  it("test_AC_INT_51_connection_test_shows_provider_not_registered_text", () => {
    const error = apiError(409, "provider_not_registered");
    expect(testErrorText(error)).toBe(PROVIDER_NOT_REGISTERED_TEXT);
  });
});
