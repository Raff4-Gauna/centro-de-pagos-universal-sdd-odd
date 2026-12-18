import { describe, expect, it } from "vitest";

import type { Provider } from "../hooks/useProviderCatalog";
import {
  CONNECTION_FORM_ERRORS,
  connectionResolver,
  type ConnectionValues,
  connectionValuesFor,
} from "./create-integration-form";
import { fieldSpec } from "./schema.test-helpers";
import { SCHEMA_FIELD_ERRORS } from "./schema-to-zod";

const PROVIDER: Provider = {
  provider_code: "alfa",
  display_name: "Proveedor Alfa",
  environments: ["test", "production"],
  capabilities: [],
  fields: {
    credentials: [fieldSpec({ name: "api_token", label: "Token", secret: true })],
    configuration: [fieldSpec({ name: "legend", label: "Leyenda", required: false })],
    branch_link: [],
  },
};
const VALUES: ConnectionValues = {
  name: " Mostrador ",
  environment: "test",
  credentials: { api_token: "fake-secret-token" },
  configuration: { legend: "" },
};

const check = (changes: Partial<ConnectionValues> = {}) =>
  connectionResolver(PROVIDER)({ ...VALUES, ...changes }, undefined, {
    fields: {},
    shouldUseNativeValidation: false,
  });

describe("connectionResolver (RF-INT-02, RN-INT-07)", () => {
  it("test_RF_INT_02_gives_the_body_to_send", async () => {
    expect(await check()).toEqual({
      values: {
        name: "Mostrador",
        environment: "test",
        credentials: { api_token: "fake-secret-token" },
        configuration: {},
      },
      errors: {},
    });
  });

  it("test_RN_INT_07_an_error_keeps_the_whole_path_of_its_field", async () => {
    const { values, errors } = await check({ name: "  ", credentials: { api_token: "" } });
    expect(values).toEqual({});
    expect(errors.name?.message).toBe(CONNECTION_FORM_ERRORS.nameRequired);
    expect(errors.credentials?.api_token?.message).toBe(SCHEMA_FIELD_ERRORS.required("Token"));
  });

  it("test_RN_INT_01_the_name_is_counted_in_characters", async () => {
    expect((await check({ name: "😀".repeat(120) })).errors).toEqual({});
    const { errors } = await check({ name: "a".repeat(121) });
    expect(errors.name?.message).toBe(CONNECTION_FORM_ERRORS.nameTooLong);
  });

  it("test_RN_INT_03_the_environment_is_one_the_provider_declares", async () => {
    const { errors } = await check({ environment: "staging" });
    expect(errors.environment?.message).toBe(CONNECTION_FORM_ERRORS.environment);
  });

  it("test_RN_INT_03_only_a_single_environment_comes_chosen", () => {
    expect(connectionValuesFor(PROVIDER, "Caja").environment).toBe("");
    const single: Provider = { ...PROVIDER, environments: ["production"] };
    expect(connectionValuesFor(single, "Caja")).toEqual({
      name: "Caja",
      environment: "production",
      credentials: { api_token: "" },
      configuration: { legend: "" },
    });
  });
});
