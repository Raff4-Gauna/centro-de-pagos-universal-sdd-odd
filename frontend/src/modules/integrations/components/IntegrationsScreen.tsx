"use client";

import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Typography from "@mui/material/Typography";
import { useState } from "react";

import { EmptyState } from "@/components/EmptyState";
import { ErrorNotice } from "@/components/ErrorNotice";
import { formatDateTime } from "@/modules/identity/lib/format-dates";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";
import {
  allowedActionsOf,
  useCurrentOrganizationDetails,
} from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";

import {
  type Integration,
  INTEGRATION_FILTERS,
  type IntegrationFilter,
  useIntegrations,
} from "../hooks/useIntegrations";
import {
  CardField,
  IntegrationCard,
  IntegrationCardGrid,
  IntegrationCardsSkeleton,
} from "./IntegrationCard";

// Configuración → Integraciones (RF-INT-03, spec §14, design.md §3.9): every integration of the
// active company, the disconnected ones too (Q-445 a hides them only in Inicio), filtered by
// activity. The section is owner's and admin's, but `GET /api/integrations/` answers every role
// with the summary (RN-INT-20): the screen asks for the list only once the company's
// `allowed_actions` bring `integration_provider.list` (Q-434 a), and a `403` says the same.
// States: loading (skeleton cards), error ("Reintentar"), no permission (without the filter),
// empty (per filter); a suspended company reads the list under the shell's banner. Of
// `management` a card shows only the date of the last check. Two places wait for their task, so
// there is no dead button or link: "Conectar" (T-INT-45, with `integration.create`, Q-447 a) goes
// next to the filter and as the `action` of the "all" empty state; the link to the detail
// (T-INT-46), in `ConfiguredCard`.
export const INTEGRATIONS_TEXTS = {
  title: "Integraciones",
  filterLabel: "Filtrar integraciones por estado",
  filters: {
    all: "Todas",
    active: "Activas",
    inactive: "Inactivas",
    disconnected: "Desconectadas",
  },
  checkedAt: "Última verificación",
  neverChecked: "Sin verificaciones",
  loading: "Cargando integraciones",
  empty: {
    all: "Todavía no conectaste ningún proveedor",
    active: "No hay integraciones activas",
    inactive: "No hay integraciones inactivas",
    disconnected: "No hay integraciones desconectadas",
  },
  forbidden: "No tenés permiso para ver esta sección",
} as const;

export const INTEGRATIONS_SKELETONS = 6;

const SECTION_ACTION = "integration_provider.list";

function ConfiguredCard({ integration }: Readonly<{ integration: Integration }>) {
  const { management } = integration;
  return (
    <IntegrationCard integration={integration} heading="h2">
      {management === undefined ? null : (
        <CardField label={INTEGRATIONS_TEXTS.checkedAt}>
          <Typography variant="body2">
            {management.connection_checked_at === null
              ? INTEGRATIONS_TEXTS.neverChecked
              : formatDateTime(management.connection_checked_at)}
          </Typography>
        </CardField>
      )}
    </IntegrationCard>
  );
}

function LoadingCards() {
  return (
    <IntegrationCardsSkeleton label={INTEGRATIONS_TEXTS.loading} count={INTEGRATIONS_SKELETONS} />
  );
}

function IntegrationsFilter({
  filter,
  onChange,
}: Readonly<{ filter: IntegrationFilter; onChange: (filter: IntegrationFilter) => void }>) {
  return (
    <ToggleButtonGroup
      exclusive
      size="small"
      aria-label={INTEGRATIONS_TEXTS.filterLabel}
      value={filter}
      onChange={(_event, value: IntegrationFilter | null) => {
        if (value !== null) onChange(value);
      }}
      className="tw-flex-wrap tw-self-start"
    >
      {INTEGRATION_FILTERS.map((value) => (
        <ToggleButton key={value} value={value}>
          {INTEGRATIONS_TEXTS.filters[value]}
        </ToggleButton>
      ))}
    </ToggleButtonGroup>
  );
}

function IntegrationsList({
  integrations,
  filter,
}: Readonly<{ integrations: ReturnType<typeof useIntegrations>; filter: IntegrationFilter }>) {
  if (integrations.isPending) {
    return <LoadingCards />;
  }
  if (integrations.isError) {
    return (
      <ErrorNotice
        message={integrations.error.title}
        onRetry={() => void integrations.refetch()}
        retrying={integrations.isFetching}
      />
    );
  }
  if (integrations.data.length === 0) {
    return <EmptyState title={INTEGRATIONS_TEXTS.empty[filter]} />;
  }
  return (
    <IntegrationCardGrid>
      {integrations.data.map((integration) => (
        <ConfiguredCard key={integration.id} integration={integration} />
      ))}
    </IntegrationCardGrid>
  );
}

// Mounted only for who may open the section: it is what asks for the list.
function FilteredIntegrations({ organizationId }: Readonly<{ organizationId: string | null }>) {
  const [filter, setFilter] = useState<IntegrationFilter>("all");
  const integrations = useIntegrations(organizationId, filter);
  if (integrations.error?.status === 403) {
    return <EmptyState title={INTEGRATIONS_TEXTS.forbidden} />;
  }
  return (
    <>
      <IntegrationsFilter filter={filter} onChange={setFilter} />
      <IntegrationsList integrations={integrations} filter={filter} />
    </>
  );
}

function IntegrationsBody({ organizationId }: Readonly<{ organizationId: string | null }>) {
  const details = useCurrentOrganizationDetails(organizationId);
  if (details.isPending) {
    return <LoadingCards />;
  }
  // Unknown actions allow nothing, but they are not a "no" either: the person can retry.
  if (details.data === undefined) {
    return (
      <ErrorNotice
        message={details.error.title}
        onRetry={() => void details.refetch()}
        retrying={details.isFetching}
      />
    );
  }
  return allowedActionsOf(details.data).has(SECTION_ACTION) ? (
    <FilteredIntegrations organizationId={organizationId} />
  ) : (
    <EmptyState title={INTEGRATIONS_TEXTS.forbidden} />
  );
}

export function IntegrationsScreen() {
  const { organizationId } = useActiveOrganization();
  return (
    <div className="tw-flex tw-flex-col tw-gap-4">
      <Typography component="h1" variant="h5">
        {INTEGRATIONS_TEXTS.title}
      </Typography>
      {/* Keyed by the company: the filter never outlives the company it was picked for. */}
      <IntegrationsBody key={organizationId ?? ""} organizationId={organizationId} />
    </div>
  );
}
