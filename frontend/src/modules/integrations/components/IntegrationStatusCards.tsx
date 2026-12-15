"use client";

import Chip, { type ChipProps } from "@mui/material/Chip";
import Paper from "@mui/material/Paper";
import Skeleton from "@mui/material/Skeleton";
import Typography from "@mui/material/Typography";
import { type ReactNode, useId } from "react";

import { EmptyState } from "@/components/EmptyState";
import { ErrorNotice } from "@/components/ErrorNotice";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { type Integration, useIntegrations } from "../hooks/useIntegrations";
import {
  CAPABILITY_LABELS,
  CONNECTION_STATUS_LABELS,
  ENVIRONMENT_LABELS,
  INTEGRATION_STATUS_LABELS,
} from "../lib/integration-labels";

// Inicio (RF-INT-03, spec §14, design.md §3.9, 07 §5.2): one card per active or inactive
// integration of the active company (a disconnected one is seen only in Configuración, Q-445 a),
// with the summary every role reads (RN-INT-20): name, provider, environment, activity, connection
// and capabilities. `management` (owner and admin) is never shown here. Every state is a text; the
// colour only goes with it. "Último evento" comes with SPEC-07, and no card links to screens that
// do not exist yet.
export const STATUS_CARDS_TEXTS = {
  title: "Integraciones",
  status: "Estado",
  connection: "Conexión",
  capabilities: "Capacidades",
  noCapabilities: "Sin capacidades disponibles",
  providerUnavailable: "Proveedor no disponible: no admite cobros nuevos.",
  loading: "Cargando integraciones",
  empty: "Todavía no conectaste ningún proveedor",
  emptyDescription: "Acá vas a ver el estado de las integraciones de tu empresa.",
  forbidden: "No tenés permiso para ver las integraciones",
} as const;

export const STATUS_CARDS_SKELETONS = 3;

const GRID = "tw-grid tw-grid-cols-1 tw-gap-4 sm:tw-grid-cols-2 lg:tw-grid-cols-3";

const CONNECTION_COLORS: Readonly<Record<Integration["connection_status"], ChipProps["color"]>> = {
  unverified: "default",
  connected: "success",
  connection_error: "warning",
  credentials_invalid: "error",
};

function Field({ label, children }: Readonly<{ label: string; children: ReactNode }>) {
  return (
    <div className="tw-flex tw-flex-wrap tw-items-center tw-gap-2">
      <Typography component="dt" variant="body2" color="text.secondary">
        {label}
      </Typography>
      <dd className="tw-m-0 tw-flex tw-flex-wrap tw-gap-1">{children}</dd>
    </div>
  );
}

function StatusCard({ integration }: Readonly<{ integration: Integration }>) {
  const nameId = useId();
  const { status, connection_status, capabilities } = integration;
  return (
    <Paper
      component="li"
      variant="outlined"
      aria-labelledby={nameId}
      className="tw-flex tw-min-w-0 tw-flex-col tw-gap-3 tw-p-4"
    >
      <div>
        <Typography id={nameId} component="h3" variant="subtitle1" className="tw-break-words">
          {integration.name}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {`${integration.provider_display_name} · ${ENVIRONMENT_LABELS[integration.environment]}`}
        </Typography>
      </div>
      <dl className="tw-m-0 tw-flex tw-flex-col tw-gap-2">
        <Field label={STATUS_CARDS_TEXTS.status}>
          <Chip
            size="small"
            color={status === "active" ? "success" : "default"}
            label={INTEGRATION_STATUS_LABELS[status]}
          />
        </Field>
        <Field label={STATUS_CARDS_TEXTS.connection}>
          <Chip
            size="small"
            color={CONNECTION_COLORS[connection_status]}
            label={CONNECTION_STATUS_LABELS[connection_status]}
          />
        </Field>
        <Field label={STATUS_CARDS_TEXTS.capabilities}>
          {capabilities.length === 0 ? (
            <Typography variant="body2">{STATUS_CARDS_TEXTS.noCapabilities}</Typography>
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
        </Field>
      </dl>
      {integration.provider_available ? null : (
        <Typography variant="body2">{STATUS_CARDS_TEXTS.providerUnavailable}</Typography>
      )}
    </Paper>
  );
}

function StatusCardsSkeleton() {
  return (
    <div role="status" aria-busy="true" aria-label={STATUS_CARDS_TEXTS.loading} className={GRID}>
      {Array.from({ length: STATUS_CARDS_SKELETONS }, (_, index) => (
        <Skeleton key={index} variant="rectangular" height={176} data-skeleton="card" />
      ))}
    </div>
  );
}

function StatusCardsBody() {
  const { organizationId } = useActiveOrganization();
  const integrations = useIntegrations(organizationId);
  if (integrations.isPending) {
    return <StatusCardsSkeleton />;
  }
  if (integrations.isError) {
    return integrations.error.status === 403 ? (
      <EmptyState title={STATUS_CARDS_TEXTS.forbidden} />
    ) : (
      <ErrorNotice
        message={integrations.error.title}
        onRetry={() => void integrations.refetch()}
        retrying={integrations.isFetching}
      />
    );
  }
  // Over the whole list, not per page: a page full of disconnected ones never looks empty.
  const shown = integrations.data.filter(({ status }) => status !== "disconnected");
  if (shown.length === 0) {
    return (
      <EmptyState
        title={STATUS_CARDS_TEXTS.empty}
        description={STATUS_CARDS_TEXTS.emptyDescription}
      />
    );
  }
  return (
    // `role`: Safari drops the list semantics of a `ul` without markers.
    <ul role="list" className={`tw-m-0 tw-list-none tw-p-0 ${GRID}`}>
      {shown.map((integration) => (
        <StatusCard key={integration.id} integration={integration} />
      ))}
    </ul>
  );
}

export function IntegrationStatusCards() {
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className="tw-flex tw-flex-col tw-gap-3">
      <Typography id={titleId} component="h2" variant="h6">
        {STATUS_CARDS_TEXTS.title}
      </Typography>
      <StatusCardsBody />
    </section>
  );
}
