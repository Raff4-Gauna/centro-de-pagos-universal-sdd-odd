"use client";

import Chip from "@mui/material/Chip";
import Skeleton from "@mui/material/Skeleton";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

import { formatDateTime } from "@/modules/identity/lib/format-dates";

import type { Integration } from "../hooks/useIntegrations";
import { useProviderCatalog } from "../hooks/useProviderCatalog";
import { connectionReasonText } from "../lib/connection-messages";
import { CAPABILITY_LABELS } from "../lib/integration-labels";
import type { FieldSpec } from "../lib/schema-to-zod";
import { ConnectionStatusChip } from "./ConnectionStatusChip";
import { SCHEMA_FIELDS_TEXTS } from "./SchemaFields";
import { ActivityChip, CardField } from "./IntegrationCard";

// What owner and admin read of one integration (RF-INT-03, RN-INT-04, Q-405, design.md §6.5): the
// state, the account in full, the non-secret fields and configuration in full, and of each secret
// only "Configurado" with the date of the last update. Field names become the labels of the
// provider's schema (catalog); until it is known no field is shown, and without it (a provider
// out of the catalog, Q-422 a) a field is named as the backend names it. A value is shown only if
// nothing says it is secret: neither `secret_fields` nor the schema. The webhook key is T-INT-47's.
export const SECTION_TEXTS = {
  status: "Estado",
  connection: "Conexión",
  checkedAt: "Última verificación",
  neverChecked: "Sin verificaciones",
  account: "Cuenta del proveedor",
  noAccount: "Todavía no se conoce: la da la primera prueba de conexión que sale bien.",
  unconfirmed:
    "La cuenta está sin confirmar: no admite cobros nuevos hasta que una prueba de conexión salga bien.",
  capabilities: "Capacidades",
  noCapabilities: "Sin capacidades disponibles",
  createdAt: "Creada",
  deactivatedAt: "Desactivada",
  disconnectedAt: "Desconectada",
  providerUnavailable: "Proveedor no disponible: no admite cobros nuevos.",
  credentials: "Credenciales",
  configuration: "Configuración",
  noCredentials: "Sin credenciales: se borraron al desconectarla.",
  noConfiguration: "Sin datos de configuración.",
  loadingFields: "Cargando los datos de la integración",
  configured: (date: string) => `Configurado · actualizado el ${date}`,
  hidden: "Configurado",
  notConfigured: "Sin configurar",
  empty: "Sin especificar",
} as const;

type Management = NonNullable<Integration["management"]>;
type Row = Readonly<{ name: string; value: string }>;

const T = SECTION_TEXTS;

function Fields({ title, rows, empty }: Readonly<{ title: string; rows: Row[]; empty: string }>) {
  return (
    <section aria-label={title} className="tw-flex tw-flex-col tw-gap-2">
      <Typography component="h2" variant="h6">
        {title}
      </Typography>
      {rows.length === 0 ? (
        <Typography variant="body2">{empty}</Typography>
      ) : (
        <dl className="tw-m-0 tw-flex tw-flex-col tw-gap-2">
          {rows.map(({ name, value }) => (
            <CardField key={name} label={name}>
              <Typography variant="body2" className="tw-break-all">
                {value}
              </Typography>
            </CardField>
          ))}
        </dl>
      )}
    </section>
  );
}

// What a saved value that is not secret looks like on screen.
export function plainValue(value: unknown): string {
  if (typeof value === "boolean") {
    return value ? SCHEMA_FIELDS_TEXTS.yes : SCHEMA_FIELDS_TEXTS.no;
  }
  return typeof value === "string" || typeof value === "number" ? String(value) : T.empty;
}

function rowsOf(
  values: Readonly<Record<string, unknown>>,
  specs: readonly FieldSpec[],
  secrets: ReadonlyMap<string, string>,
): Row[] {
  const specOf = (name: string) => specs.find((spec) => spec.name === name);
  const rows = new Map<string, string>(secrets);
  for (const [name, value] of Object.entries(values)) {
    const secret = rows.has(name) || specOf(name)?.secret === true;
    rows.set(name, secret ? (rows.get(name) ?? T.hidden) : plainValue(value));
  }
  return [...rows].map(([name, value]) => ({ name: specOf(name)?.label ?? name, value }));
}

function SettingsFields({ organizationId, providerCode, management }: SettingsProps) {
  const catalog = useProviderCatalog(organizationId);
  if (catalog.isPending) {
    return (
      <div role="status" aria-busy="true" aria-label={T.loadingFields}>
        <Skeleton variant="rounded" height={96} />
      </div>
    );
  }
  const provider = catalog.data?.find(({ provider_code: code }) => code === providerCode);
  const { credentials, configuration } = management;
  const date = credentials === null ? "" : formatDateTime(credentials.updated_at);
  const secrets = new Map(
    (credentials?.secret_fields ?? []).map(({ name, configured }) => [
      name,
      configured ? T.configured(date) : T.notConfigured,
    ]),
  );
  const specs = [
    ...(provider?.fields.credentials ?? []),
    ...(provider?.fields.configuration ?? []),
  ];
  return (
    <>
      {credentials === null ? (
        <Fields title={T.credentials} rows={[]} empty={T.noCredentials} />
      ) : (
        <Fields
          title={T.credentials}
          rows={rowsOf(credentials.public_fields, specs, secrets)}
          empty={T.noCredentials}
        />
      )}
      <Fields
        title={T.configuration}
        rows={rowsOf(configuration, specs, new Map())}
        empty={T.noConfiguration}
      />
    </>
  );
}

function DateField({ label, date }: Readonly<{ label: string; date: string | null }>) {
  return date === null ? null : (
    <CardField label={label}>
      <Typography variant="body2">{formatDateTime(date)}</Typography>
    </CardField>
  );
}

function Text({ children }: Readonly<{ children: ReactNode }>) {
  return <Typography variant="body2">{children}</Typography>;
}

type SettingsProps = Readonly<{
  organizationId: string;
  providerCode: string;
  management: Management;
}>;

export function IntegrationDetailSections({
  organizationId,
  integration,
  management,
}: Readonly<{ organizationId: string; integration: Integration; management: Management }>) {
  const { connection_status: status, capabilities } = integration;
  const failed = status === "connection_error" || status === "credentials_invalid";
  return (
    <>
      <dl className="tw-m-0 tw-flex tw-flex-col tw-gap-2">
        <CardField label={T.status}>
          <ActivityChip status={integration.status} />
        </CardField>
        <CardField label={T.connection}>
          <ConnectionStatusChip status={status} />
        </CardField>
        {failed ? <Text>{connectionReasonText(management.connection_reason)}</Text> : null}
        <CardField label={T.checkedAt}>
          <Text>
            {management.connection_checked_at === null
              ? T.neverChecked
              : formatDateTime(management.connection_checked_at)}
          </Text>
        </CardField>
        <CardField label={T.account}>
          <Text>{management.account_id ?? T.noAccount}</Text>
        </CardField>
        {management.account_unconfirmed ? <Text>{T.unconfirmed}</Text> : null}
        <CardField label={T.capabilities}>
          {capabilities.length === 0 ? (
            <Text>{T.noCapabilities}</Text>
          ) : (
            capabilities.map((capability) => (
              <Chip
                key={capability}
                size="small"
                variant="outlined"
                label={CAPABILITY_LABELS[capability]}
              />
            ))
          )}
        </CardField>
        <DateField label={T.createdAt} date={management.created_at} />
        <DateField label={T.deactivatedAt} date={management.deactivated_at} />
        <DateField label={T.disconnectedAt} date={management.disconnected_at} />
      </dl>
      {integration.provider_available ? null : <Text>{T.providerUnavailable}</Text>}
      <SettingsFields
        organizationId={organizationId}
        providerCode={integration.provider_code}
        management={management}
      />
    </>
  );
}
