import { describe, expect, it } from "vitest";

import { editValues, rebase, wouldOverwrite } from "./edit-integration-form";
import { fieldSpec } from "./schema.test-helpers";

// What counts as writing over a change of somebody else (RF-INT-04, design.md §6.1).
const specs = ["legend", "note"].map((name) => fieldSpec({ name, label: name, required: false }));
const base = { name: "Mostrador", configuration: { legend: "a", note: "b" } };
const mine = { configuration: { legend: "mine", note: "b" } };

describe("wouldOverwrite and rebase (RF-INT-04)", () => {
  it.each([
    ["nothing changed", base, false],
    ["only the name, which is not sent", { ...base, name: "Otro" }, false],
    ["another value", { ...base, configuration: { legend: "theirs", note: "b" } }, true],
    ["a field was added", { ...base, configuration: { legend: "a", note: "b", extra: 1 } }, true],
    ["a field was removed", { ...base, configuration: { legend: "a" } }, true],
    ["it is already saved as it is sent", { ...base, ...mine }, false],
  ])("test_RF_INT_04_%s", (_case, now, expected) => {
    expect(wouldOverwrite(base, now, mine)).toBe(expected);
  });

  it("test_RF_INT_04_only_what_both_changed_clashes", () => {
    const values = { ...editValues(base, specs), configuration: { legend: "mine", note: "mine" } };
    const now = { name: "Otro", configuration: { legend: "a", note: "theirs" } };
    const { values: next, nameClash, clashes } = rebase(values, base, now, specs);
    expect(next).toEqual({ name: "Otro", configuration: { legend: "mine", note: "mine" } });
    expect(nameClash).toBe(false);
    expect(clashes.map(({ name }) => name)).toEqual(["note"]);
  });
});
