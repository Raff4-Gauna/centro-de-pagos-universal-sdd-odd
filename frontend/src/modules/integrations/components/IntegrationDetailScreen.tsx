"use client";

import MuiLink from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { type ReactNode, useCallback, useState } from "react";

import { EmptyState } from "@/components/EmptyState";
import { ErrorNotice } from "@/components/ErrorNotice";
import { PageSkeleton } from "@/components/PageSkeleton";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";
import {
  allowedActionsOf,
  useCurrentOrganizationDetails,
} from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";

import { useIntegration } from "../hooks/useIntegration";
import type { Integration } from "../hooks/useIntegrations";
import { ENVIRONMENT_LABELS } from "../lib/integration-labels";
import { INTEGRATIONS_PATH, isIntegrationId } from "../lib/integration-paths";
import { ConnectionTestButton } from "./ConnectionTestButton";
import { CredentialsAction } from "./CredentialsDialog";
import { EditIntegrationAction } from "./EditIntegrationDialog";
import { IntegrationLifecycleActions } from "./IntegrationLifecycleDialogs";
import { IntegrationDetailSections } from "./IntegrationDetailSections";
import { WebhookKeyPanel } from "./WebhookKeyPanel";

// Configuración → Integraciones → one integration (RF-INT-03..06, RF-INT-14, spec §14, design.md
// §3.9). Owner's and admin's: it is asked for only once the company's `allowed_actions` bring
// `integration_provider.list` (Q-434 a), and an answer without `management` (the summary of
// operator and viewer, RN-INT-20) or a `403` is "sin permiso" too. States: loading (skeleton),
// error ("Reintentar"), it does not exist (`404`, or an address that is no id: never asked), no
// permission; a suspended company reads it under the shell's banner, with no action. Each action
// shows only if the integration's `allowed_actions` bring it: beside "Probar conexión", editing
// (EditIntegrationDialog), the credentials (CredentialsDialog) and the lifecycle (IntegrationLifecycleDialogs); the webhook key
// after the fields (WebhookKeyPanel). The key per company drops this one on a change of company.
export const DETAIL_TEXTS = {
  title: "Integración",
  back: "Volver a Integraciones",
  forbidden: "No tenés permiso para ver esta integración",
  missing: "Esta integración no existe",
  missingDescription: "Puede ser de otra empresa o haber sido escrita mal en la dirección.",
} as const;

const SECTION_ACTION = "integration_provider.list";
const TEST_ACTION = "integration.test_connection";
const REGENERATE_ACTION = "integration.regenerate_webhook_key";

type Management = NonNullable<Integration["management"]>;

// What only another action changes (design.md §3.9, 1.0.14): when the detail is read again with a
// new value, the result of "Probar conexión" goes away. The test itself writes only the state and
// the reason of the connection, the date of the test and the account, so its own reading again
// keeps it; the actions allowed, the provider's availability and the capabilities do not count.
function testResultKey(integration: Integration, management: Management): string {
  return JSON.stringify([
    integration.status,
    integration.name,
    management.configuration,
    management.credentials?.updated_at ?? null,
    management.webhook_route_key,
    management.deactivated_at,
    management.disconnected_at,
  ]);
}

function Frame({ title, children }: Readonly<{ title: string; children: ReactNode }>) {
  return (
    <div className="tw-flex tw-flex-col tw-gap-4">
      <MuiLink component={NextLink} href={INTEGRATIONS_PATH} className="tw-self-start">
        {DETAIL_TEXTS.back}
      </MuiLink>
      <Typography component="h1" variant="h5" className="tw-break-words">
        {title}
      </Typography>
      {children}
    </div>
  );
}

function Missing() {
  return (
    <Frame title={DETAIL_TEXTS.title}>
      <EmptyState title={DETAIL_TEXTS.missing} description={DETAIL_TEXTS.missingDescription} />
    </Frame>
  );
}

function Forbidden() {
  return (
    <Frame title={DETAIL_TEXTS.title}>
      <EmptyState title={DETAIL_TEXTS.forbidden} />
    </Frame>
  );
}

function Shown({
  organizationId,
  integration,
  refreshedAt,
  refresh,
}: Readonly<{
  organizationId: string;
  integration: Integration;
  refreshedAt: number;
  refresh: ReactNode;
}>) {
  // Tests requested from here that ended: from each one on, its result is what counts (H-32).
  const [testsDone, setTestsDone] = useState(0);
  const onTested = useCallback(() => setTestsDone((done) => done + 1), []);
  const { management } = integration;
  if (management === undefined) {
    return <Forbidden />;
  }
  return (
    <Frame title={integration.name}>
      <Typography variant="body2" color="text.secondary" className="-tw-mt-3">
        {`${integration.provider_display_name} · ${ENVIRONMENT_LABELS[integration.environment]}`}
      </Typography>
      {refresh}
      <ConnectionTestButton
        organizationId={organizationId}
        integrationId={integration.id}
        allowed={integration.allowed_actions.includes(TEST_ACTION)}
        resultKey={testResultKey(integration, management)}
        refreshedAt={refreshedAt}
        onTested={onTested}
      />
      <div className="tw-flex tw-flex-wrap tw-items-center tw-gap-2">
        <EditIntegrationAction organizationId={organizationId} integration={integration} />
        <CredentialsAction
          organizationId={organizationId}
          integration={integration}
          testsDone={testsDone}
        />
        <IntegrationLifecycleActions organizationId={organizationId} integration={integration} />
      </div>
      <IntegrationDetailSections
        organizationId={organizationId}
        integration={integration}
        management={management}
      />
      <WebhookKeyPanel
        organizationId={organizationId}
        integrationId={integration.id}
        webhookKey={management.webhook_route_key}
        canRegenerate={integration.allowed_actions.includes(REGENERATE_ACTION)}
      />
    </Frame>
  );
}

function LoadedDetail({
  organizationId,
  integrationId,
}: Readonly<{ organizationId: string; integrationId: string }>) {
  const query = useIntegration(organizationId, integrationId);
  const status = query.error?.status;
  if (status === 403) {
    return <Forbidden />;
  }
  if (status === 404) {
    return <Missing />;
  }
  const notice = query.isError ? (
    <ErrorNotice
      message={query.error.title}
      onRetry={() => void query.refetch()}
      retrying={query.isFetching}
    />
  ) : null;
  if (query.data !== undefined) {
    // A reading again that fails ends the wait of a test's result too (ConnectionTestButton).
    const refreshedAt = Math.max(query.dataUpdatedAt, query.errorUpdatedAt);
    return (
      <Shown
        organizationId={organizationId}
        integration={query.data}
        refreshedAt={refreshedAt}
        refresh={notice}
      />
    );
  }
  return notice === null ? (
    <PageSkeleton variant="detail" />
  ) : (
    <Frame title={DETAIL_TEXTS.title}>{notice}</Frame>
  );
}

function DetailBody({
  organizationId,
  integrationId,
}: Readonly<{ organizationId: string; integrationId: string }>) {
  const details = useCurrentOrganizationDetails(organizationId);
  if (details.isPending) {
    return <PageSkeleton variant="detail" />;
  }
  if (details.data === undefined) {
    return (
      <Frame title={DETAIL_TEXTS.title}>
        <ErrorNotice
          message={details.error.title}
          onRetry={() => void details.refetch()}
          retrying={details.isFetching}
        />
      </Frame>
    );
  }
  return allowedActionsOf(details.data).has(SECTION_ACTION) ? (
    <LoadedDetail organizationId={organizationId} integrationId={integrationId} />
  ) : (
    <Forbidden />
  );
}

export function IntegrationDetailScreen({ integrationId }: Readonly<{ integrationId: string }>) {
  const { organizationId } = useActiveOrganization();
  if (!isIntegrationId(integrationId)) {
    return <Missing />;
  }
  if (organizationId === null) {
    return <PageSkeleton variant="detail" />;
  }
  return (
    <DetailBody
      key={organizationId}
      organizationId={organizationId}
      integrationId={integrationId}
    />
  );
}
