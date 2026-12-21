import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { ActionRefusal } from "../lib/integration-action-errors";
import { CONFIRM_TEXTS as TEXTS, ConfirmActionDialog } from "./ConfirmActionDialog";

// The confirmation that the lifecycle of an integration (RF-INT-06) and of a link (RF-INT-10)
// share: what it does with each answer.
const refusal = (changes: Partial<ActionRefusal>): ActionRefusal => ({
  message: "Mensaje",
  fields: [],
  final: false,
  uncertain: false,
  ...changes,
});

function open(refused: ActionRefusal) {
  const onDone = vi.fn();
  const refusalOf = vi.fn(() => refused);
  render(
    <ConfirmActionDialog
      title="Título"
      body="Cuerpo"
      color="warning"
      pending={false}
      run={() => Promise.resolve({ ok: false, error: new Error("x") })}
      refusalOf={refusalOf}
      onClose={() => undefined}
      onDone={onDone}
    />,
  );
  return { onDone, refusalOf };
}
const confirm = () => userEvent.click(screen.getByRole("button", { name: TEXTS.confirm }));

describe("ConfirmActionDialog (RF-INT-06, RF-INT-10)", () => {
  it.each([
    ["uncertain", refusal({ uncertain: true }), "MuiAlert-colorWarning"],
    ["refused", refusal({}), "MuiAlert-colorError"],
    ["final", refusal({ final: true }), "MuiAlert-colorError"],
  ])(
    "test_RF_INT_06_%s_is_said_with_its_severity_and_takes_the_focus",
    async (_case, refused, severity) => {
      const { onDone } = open(refused);
      await confirm();
      const alert = await screen.findByRole("alert");
      expect(alert).toHaveTextContent("Mensaje");
      expect(alert).toHaveClass(severity);
      await waitFor(() => expect(alert).toHaveFocus());
      expect(onDone).not.toHaveBeenCalled();
    },
  );

  it("test_RF_INT_06_the_next_refusal_is_told_about_an_uncertain_one", async () => {
    const { refusalOf } = open(refusal({ uncertain: true }));
    await confirm();
    await screen.findByRole("alert");
    await confirm();
    await waitFor(() => expect(refusalOf).toHaveBeenCalledTimes(2));
    expect(refusalOf).toHaveBeenNthCalledWith(1, expect.any(Error), false);
    expect(refusalOf).toHaveBeenNthCalledWith(2, expect.any(Error), true);
  });
});
