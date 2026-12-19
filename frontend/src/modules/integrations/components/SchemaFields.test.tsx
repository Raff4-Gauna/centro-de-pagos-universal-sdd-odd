import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderToStaticMarkup } from "react-dom/server";
import { useForm } from "react-hook-form";
import { describe, expect, it, vi } from "vitest";

import { zodResolver } from "@/lib/form-resolver";

import {
  type FieldSpec,
  initialSchemaValues,
  SCHEMA_FIELD_ERRORS,
  type SchemaOutput,
  schemaToZod,
  type SchemaValues,
} from "../lib/schema-to-zod";
import { fieldSpec } from "../lib/schema.test-helpers";
import { SCHEMA_FIELDS_TEXTS, SchemaFields } from "./SchemaFields";

const TOKEN = fieldSpec({
  name: "api_token",
  label: "Token de acceso",
  secret: true,
  help_text: "Empieza con fake-.",
  pattern: "fake-[A-Za-z0-9-]{4,64}",
});
const LABEL = fieldSpec({ name: "statement_label", label: "Texto del resumen", required: false });
const MODE = fieldSpec({ name: "mode", label: "Modo", type: "choice", choices: ["uno", "dos"] });
const NOTIFY = fieldSpec({ name: "notify", label: "Avisar", type: "boolean", required: false });

type FormProps = Readonly<{
  fields: readonly FieldSpec[];
  values?: SchemaValues;
  disabled?: boolean;
  onSend?: (values: SchemaOutput) => void;
}>;

function Form({ fields, values, disabled, onSend = () => undefined }: FormProps) {
  const { control, handleSubmit, reset } = useForm<SchemaValues, unknown, SchemaOutput>({
    defaultValues: values ?? initialSchemaValues(fields),
    resolver: zodResolver(schemaToZod(fields)),
  });
  return (
    <form noValidate onSubmit={(event) => void handleSubmit((sent) => onSend(sent))(event)}>
      <SchemaFields fields={fields} control={control} disabled={disabled} />
      <button type="submit">Enviar</button>
      <button type="button" onClick={() => reset()}>
        Limpiar
      </button>
    </form>
  );
}

// A form with sections, as "Conectar" has, and the backend's answer about one of its fields.
function SectionForm() {
  const { control, setError } = useForm({ defaultValues: { credentials: { api_token: "" } } });
  const refuse = () =>
    setError("credentials.api_token", { type: "server", message: "Este campo no es válido." });
  return (
    <form>
      <SchemaFields fields={[TOKEN]} control={control} section="credentials" />
      <button type="button" onClick={refuse}>
        Rechazar
      </button>
    </form>
  );
}

// The markup and every attribute (selectors, session recorders, "save page"), not the property
// `value` of the input, which is where the browser keeps what is typed.
function markupHolds(root: Element, text: string): boolean {
  const attributes = [root, ...root.querySelectorAll("*")].flatMap((element) => [
    ...element.attributes,
  ]);
  return root.outerHTML.includes(text) || attributes.some(({ value }) => value.includes(text));
}

const secretInput = () => screen.getByLabelText<HTMLInputElement>(/Token de acceso/);
const submit = () => userEvent.click(screen.getByRole("button", { name: "Enviar" }));

async function choose(label: RegExp, option: string) {
  await userEvent.click(screen.getByRole("combobox", { name: label }));
  await userEvent.click(screen.getByRole("option", { name: option }));
}

describe("SchemaFields", () => {
  it("draws the declared fields in order, with label, help and required mark", () => {
    const { container } = render(<Form fields={[TOKEN, LABEL]} />);
    const names = [...container.querySelectorAll("input")].map((input) => input.name);
    expect(names).toEqual(["api_token", "statement_label"]);

    expect(secretInput()).toBeRequired();
    expect(secretInput()).toHaveAccessibleDescription("Empieza con fake-.");
    const label = screen.getByRole("textbox", { name: "Texto del resumen" });
    expect(label).not.toBeRequired();
    expect(label).toHaveAttribute("type", "text");
  });

  it("draws nothing for a section without fields", () => {
    const { container } = render(<Form fields={[]} />);
    expect(container.querySelector("input")).toBeNull();
  });

  it("disables every field while the request runs", () => {
    render(<Form fields={[TOKEN, LABEL, MODE]} disabled />);
    expect(secretInput()).toBeDisabled();
    expect(screen.getByRole("textbox", { name: /Texto/ })).toBeDisabled();
    expect(screen.getByRole("combobox")).toHaveAttribute("aria-disabled", "true");
  });

  it("names the field with the mistake, tied to its input", async () => {
    const onSend = vi.fn();
    render(<Form fields={[TOKEN, LABEL]} onSend={onSend} />);
    expect(secretInput()).not.toHaveAttribute("aria-invalid", "true");
    await submit();

    expect(secretInput()).toHaveAttribute("aria-invalid", "true");
    expect(secretInput()).toHaveAccessibleDescription(
      `${SCHEMA_FIELD_ERRORS.required("Token de acceso")} Empieza con fake-.`,
    );
    expect(secretInput()).toHaveFocus();
    expect(onSend).not.toHaveBeenCalled();
  });

  it("puts the backend's error under the field of its section", async () => {
    render(<SectionForm />);
    await userEvent.click(screen.getByRole("button", { name: "Rechazar" }));

    expect(secretInput()).toHaveAttribute("name", "credentials.api_token");
    expect(secretInput()).toHaveAttribute("aria-invalid", "true");
    expect(secretInput()).toHaveAccessibleDescription(
      "Este campo no es válido. Empieza con fake-.",
    );
  });

  it("offers the choices and sends a boolean only if it was answered", async () => {
    const onSend = vi.fn();
    render(<Form fields={[MODE, NOTIFY]} onSend={onSend} />);
    await choose(/Modo/, "dos");
    await submit();
    expect(onSend).toHaveBeenLastCalledWith({ mode: "dos" });

    await choose(/Avisar/, SCHEMA_FIELDS_TEXTS.no);
    await submit();
    expect(onSend).toHaveBeenLastCalledWith({ mode: "dos", notify: false });

    await choose(/Avisar/, SCHEMA_FIELDS_TEXTS.none);
    await submit();
    expect(onSend).toHaveBeenLastCalledWith({ mode: "dos" });
  });

  it("shows a saved value, and none if it is no longer offered", () => {
    render(<Form fields={[LABEL, MODE]} values={{ statement_label: "Kiosco", mode: "tres" }} />);
    expect(screen.getByRole("textbox", { name: /Texto/ })).toHaveValue("Kiosco");
    expect(screen.getByRole("combobox")).not.toHaveTextContent("tres");
  });
});

describe("a secret field (RN-INT-04)", () => {
  const PRELOADED = { api_token: "fake-preloaded" };

  it("is a password input the browser does not fill in", () => {
    render(<Form fields={[TOKEN]} />);
    expect(secretInput()).toHaveAttribute("type", "password");
    expect(secretInput()).toHaveAttribute("autocomplete", "new-password");
    expect(secretInput()).toHaveValue("");
  });

  it("never shows nor sends a value the form was given, also after a reset", async () => {
    // Not even in the first render, before the form drops it.
    expect(renderToStaticMarkup(<Form fields={[TOKEN]} values={PRELOADED} />)).not.toContain(
      PRELOADED.api_token,
    );
    const onSend = vi.fn();
    render(<Form fields={[TOKEN]} values={PRELOADED} onSend={onSend} />);
    expect(secretInput()).toHaveValue("");
    await submit();
    expect(onSend).not.toHaveBeenCalled();
    expect(secretInput()).toHaveAttribute("aria-invalid", "true");

    await userEvent.click(screen.getByRole("button", { name: "Limpiar" }));
    expect(secretInput()).toHaveValue("");
    await submit();
    expect(onSend).not.toHaveBeenCalled();
  });

  it("keeps what was typed out of every attribute of the page, also after a reset", async () => {
    const { container } = render(<Form fields={[TOKEN, LABEL]} />);
    await userEvent.type(secretInput(), "fake-typed");
    expect(secretInput()).toHaveValue("fake-typed");
    expect(markupHolds(container, "fake-typed")).toBe(false);

    await userEvent.click(screen.getByRole("button", { name: "Limpiar" }));
    expect(secretInput()).toHaveValue("");
  });

  it("sends what was typed and keeps it out of the error and the console", async () => {
    const logs = (["log", "info", "warn", "error"] as const).map((level) =>
      vi.spyOn(console, level).mockImplementation(() => undefined),
    );
    const onSend = vi.fn();
    const { container } = render(<Form fields={[TOKEN]} onSend={onSend} />);
    await userEvent.type(secretInput(), "fake-x!");
    await submit();
    expect(secretInput()).toHaveAttribute("aria-invalid", "true");
    expect(container.textContent).not.toContain("fake-x!");

    await userEvent.clear(secretInput());
    await userEvent.type(secretInput(), "fake-typed");
    await submit();
    expect(onSend).toHaveBeenLastCalledWith({ api_token: "fake-typed" });
    for (const log of logs) {
      expect(log).not.toHaveBeenCalled();
    }
  });
});
