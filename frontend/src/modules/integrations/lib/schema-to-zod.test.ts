import { describe, expect, it } from "vitest";

import {
  type FieldSpec,
  initialSchemaValues,
  MAX_TEXT_LENGTH,
  SCHEMA_FIELD_ERRORS as ERRORS,
  schemaToZod,
} from "./schema-to-zod";
import { fieldSpec } from "./schema.test-helpers";

// The same answers as the backend's `validate_section` (backend/tests/integrations/domain/
// test_field_validation.py), on the text a form field holds.
const VALID = "valid";

function check(changes: Partial<FieldSpec>, value: unknown) {
  const result = schemaToZod([fieldSpec(changes)]).safeParse({ field: value });
  return result.success ? VALID : result.error.issues[0]?.message;
}

function output(changes: Partial<FieldSpec>, value: string) {
  return schemaToZod([fieldSpec(changes)]).parse({ field: value });
}

describe("required and optional (RN-INT-07)", () => {
  it.each(["", undefined, null])("asks for a required field that is %j", (value) => {
    expect(check({}, value)).toBe(ERRORS.required("Campo"));
    expect(check({ type: "boolean" }, value)).toBe(ERRORS.required("Campo"));
  });

  it.each(["string", "integer", "boolean", "choice", "decimal"] as const)(
    "leaves an empty optional %s out, whatever its other rules",
    (type) => {
      const rules = { type, required: false, pattern: "x+", choices: ["a"], min_value: 5 };
      expect(output(rules, "")).toEqual({});
    },
  );

  it("does not trim: spaces count, as in the backend", () => {
    expect(output({}, " a ")).toEqual({ field: " a " });
    expect(check({ pattern: "a" }, " a ")).toBe(ERRORS.invalid("Campo"));
  });

  it("reports each field under its name and drops what is not declared", () => {
    const schema = schemaToZod([
      fieldSpec({ name: "one", label: "Uno" }),
      fieldSpec({ name: "two", label: "Dos" }),
    ]);
    const issues = schema.safeParse({ one: "", two: "" }).error?.issues ?? [];
    expect(issues.map(({ path, message }) => [path, message])).toEqual([
      [["one"], ERRORS.required("Uno")],
      [["two"], ERRORS.required("Dos")],
    ]);
    expect(schema.parse({ one: "1", two: "2", three: "3" })).toEqual({ one: "1", two: "2" });
  });
});

describe("string", () => {
  it("matches the whole value, never a part", () => {
    const pattern = "fake-[A-Za-z0-9-]{4,64}";
    expect(check({ pattern }, "fake-abcd")).toBe(VALID);
    for (const value of ["fake-abc", "xfake-abcd", "fake-abcd!", "fake-abcd\n"]) {
      expect(check({ pattern }, value)).toBe(ERRORS.invalid("Campo"));
    }
    // The alternatives are grouped before anchoring.
    expect(check({ pattern: "ab|cd" }, "abx")).toBe(ERRORS.invalid("Campo"));
    expect(check({ pattern: "ab|cd" }, "cd")).toBe(VALID);
  });

  it("counts characters as Python, not UTF-16 units, up to the general cap", () => {
    expect(check({ max_length: 3 }, "\u{1F600}".repeat(3))).toBe(VALID);
    expect(check({ max_length: 3 }, "abcd")).toBe(ERRORS.tooLong("Campo", 3));
    expect(check({}, "a".repeat(MAX_TEXT_LENGTH))).toBe(VALID);
    expect(check({}, "a".repeat(MAX_TEXT_LENGTH + 1))).toBe(
      ERRORS.tooLong("Campo", MAX_TEXT_LENGTH),
    );
  });

  it("reads Python's classes: Unicode digits, letters and spaces", () => {
    expect(check({ pattern: String.raw`\d{2}` }, "١٢")).toBe(VALID);
    expect(check({ pattern: String.raw`\w+` }, "ñandú_1")).toBe(VALID);
    expect(check({ pattern: String.raw`[\w.-]+` }, "ñ.a-1")).toBe(VALID);
    expect(check({ pattern: String.raw`\S+` }, "a b")).toBe(ERRORS.invalid("Campo"));
    expect(check({ pattern: String.raw`\s` }, "﻿")).toBe(ERRORS.invalid("Campo"));
    expect(check({ pattern: "." }, " ")).toBe(VALID);
    expect(check({ pattern: String.raw`a\-b\@[.\-]\.` }, "a-b@-.")).toBe(VALID);
  });

  it.each([
    "(?P<a>x)",
    "(?i)x",
    "(?s:.)",
    String.raw`\Ax\Z`,
    String.raw`\bx`,
    String.raw`[^\W_]`,
    String.raw`(a)?\1x`,
    "[][x]",
    "[^]x]",
    "x{,3}",
    "x++",
  ])("leaves %s to the backend: JavaScript cannot read it the same way", (pattern) => {
    expect(check({ pattern }, "whatever")).toBe(VALID);
    expect(check({ pattern, max_length: 3 }, "whatever")).toBe(ERRORS.tooLong("Campo", 3));
  });
});

describe("choice and boolean", () => {
  it("takes a declared choice only", () => {
    const choice: Partial<FieldSpec> = { type: "choice", choices: ["a", "b"] };
    expect(output(choice, "b")).toEqual({ field: "b" });
    expect(check(choice, "A")).toBe(ERRORS.option("Campo"));
  });

  it("sends a real boolean", () => {
    expect(output({ type: "boolean" }, "true")).toEqual({ field: true });
    expect(output({ type: "boolean" }, "false")).toEqual({ field: false });
    expect(check({ type: "boolean" }, "1")).toBe(ERRORS.option("Campo"));
  });
});

describe("integer", () => {
  const integer: Partial<FieldSpec> = { type: "integer", min_value: 1, max_value: 100 };

  it("sends a number within its limits, both included", () => {
    expect(output(integer, "1")).toEqual({ field: 1 });
    expect(output(integer, "100")).toEqual({ field: 100 });
    expect(check(integer, "0")).toBe(ERRORS.min("Campo", 1));
    expect(check(integer, "101")).toBe(ERRORS.max("Campo", 100));
    expect(output({ type: "integer" }, "-5")).toEqual({ field: -5 });
  });

  it.each(["1.0", "1e1", " 1", "+1", "abc", "0x1", "١"])("refuses %j", (value) => {
    expect(check(integer, value)).toBe(ERRORS.integer("Campo"));
  });

  it("refuses what a JSON number cannot carry exactly instead of sending another one", () => {
    expect(output({ type: "integer" }, "9007199254740991")).toEqual({ field: 9007199254740991 });
    expect(check({ type: "integer" }, "9007199254740993")).toBe(ERRORS.tooBig("Campo"));
  });
});

describe("decimal (C-02: text, never a float)", () => {
  const decimal: Partial<FieldSpec> = {
    type: "decimal",
    min_value: "0",
    max_value: "100.00",
    decimal_places: 2,
  };

  it("sends the text as it was written", () => {
    expect(output(decimal, "12.50")).toEqual({ field: "12.50" });
    expect(output(decimal, "100")).toEqual({ field: "100" });
    expect(output(decimal, "-0.00")).toEqual({ field: "-0.00" });
  });

  it.each(["12,50", "1e2", ".5", "5.", "+1", " 1", "NaN", "1.5\n"])("refuses %j", (value) => {
    expect(check(decimal, value)).toBe(ERRORS.decimal("Campo"));
  });

  it("counts the written decimals", () => {
    expect(check(decimal, "1.500")).toBe(ERRORS.places("Campo", 2));
    expect(check({ ...decimal, decimal_places: 0 }, "1.0")).toBe(ERRORS.places("Campo", 0));
  });

  it("compares the limits without losing precision", () => {
    expect(check(decimal, "-0.01")).toBe(ERRORS.min("Campo", "0"));
    expect(check(decimal, "100.01")).toBe(ERRORS.max("Campo", "100.00"));
    const big = { ...decimal, max_value: "9007199254740993.01" };
    expect(check(big, "9007199254740993.01")).toBe(VALID);
    expect(check(big, "9007199254740993.02")).toBe(ERRORS.max("Campo", "9007199254740993.01"));
    const below = { ...decimal, min_value: "-1.5" };
    expect(check(below, "-1.50")).toBe(VALID);
    expect(check(below, "-1.51")).toBe(ERRORS.min("Campo", "-1.5"));
  });
});

describe("secrets (RN-INT-04)", () => {
  it("never puts the value in an error", () => {
    const secret = fieldSpec({ secret: true, pattern: "fake-[a-z]+", max_length: 30 });
    for (const value of ["fake-secret-REJECTED", "fake-secret-too-long-".repeat(3)]) {
      const { error } = schemaToZod([secret]).safeParse({ field: value });
      expect(error).toBeDefined();
      expect(JSON.stringify(error?.issues) + String(error)).not.toContain("fake-secret");
    }
  });

  it("starts every field empty or with its saved value, and a secret always empty", () => {
    const fields = [
      fieldSpec({ name: "token", secret: true }),
      fieldSpec({ name: "items", type: "integer" }),
      fieldSpec({ name: "active", type: "boolean" }),
      fieldSpec({ name: "other" }),
    ];
    const saved = { token: "fake-secret-saved", items: 5, active: false, other: null, extra: "x" };
    expect(initialSchemaValues(fields, saved)).toEqual({
      token: "",
      items: "5",
      active: "false",
      other: "",
    });
    expect(initialSchemaValues(fields)).toEqual({ token: "", items: "", active: "", other: "" });
  });

  it.each([
    ["007", "7"],
    ["-00.50", "-0.50"],
    ["0", "0"],
    ["100", "100"],
  ])("test_RN_INT_07_a_decimal_%s_goes_as_the_backend_keeps_it", (raw, value) => {
    const spec = fieldSpec({ name: "fee", type: "decimal", decimal_places: 2 });
    expect(schemaToZod([spec]).parse({ fee: raw })).toEqual({ fee: value });
  });
});
