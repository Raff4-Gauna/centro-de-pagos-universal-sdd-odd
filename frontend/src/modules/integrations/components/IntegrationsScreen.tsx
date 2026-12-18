"use client";

import Button from "@mui/material/Button";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Typography from "@mui/material/Typography";
import { type ReactNode, useEffect, useRef, useState } from "react";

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
import { integrationPath } from "../lib/integration-paths";
import { CreateIntegrationDialog } from "./CreateIntegrationDialog";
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
// `management` a card shows only the date of the last check. "Conectar proveedor" (T-INT-45), next
// to the filter and as the action of the "all" empty state, exists only with `integration.create`
// in the company's `allowed_actions` (Q-447 a): never by role nor by a read permission, so a
// suspended company has no button. The name of each card links to its detail (T-INT-46).
export const INTEGRATIONS_TEXTS = {
  title: "Integraciones",
  filterLabel: "Filtrar integraciones por estado",
  filters: {
    all: "Todas",
    active: "Activas",
    inactive: "Inactivas",
    disconnected: "Desconectadas",
  },
  connect: "Conectar proveedor",
  connectFirst: "Conectar",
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
const CREATE_ACTION = "integration.create";

function ConfiguredCard({ integration }: Readonly<{ integration: Integration }>) {
  const { management } = integration;
  return (
    <IntegrationCard integration={integration} heading="h2" href={integrationPath(integration.id)}>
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
  connect,
}: Readonly<{
  integrations: ReturnType<typeof useIntegrations>;
  filter: IntegrationFilter;
  // The action of the "all" empty state; null: the person cannot connect.
  connect: ReactNode;
}>) {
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
    return (
      <EmptyState
        title={INTEGRATIONS_TEXTS.empty[filter]}
        action={filter === "all" ? connect : null}
      />
    );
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
function FilteredIntegrations({
  organizationId,
  canConnect,
}: Readonly<{ organizationId: string; canConnect: boolean }>) {
  const [filter, setFilter] = useState<IntegrationFilter>("all");
  const [connecting, setConnecting] = useState(false);
  const connectRef = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);
  const integrations = useIntegrations(organizationId, filter);
  // Closing gives the focus back to the button that opened the dialog. The one of the empty state
  // is gone if the list now has something: the focus goes to the other one, never to the page.
  useEffect(() => {
    if (!connecting && wasOpen.current && document.activeElement === document.body) {
      connectRef.current?.focus();
    }
    wasOpen.current = connecting;
  }, [connecting]);
  if (integrations.error?.status === 403) {
    return <EmptyState title={INTEGRATIONS_TEXTS.forbidden} />;
  }
  return (
    <>
      <div className="tw-flex tw-flex-wrap tw-items-center tw-justify-between tw-gap-2">
        <IntegrationsFilter filter={filter} onChange={setFilter} />
        {canConnect ? (
          <Button ref={connectRef} variant="contained" onClick={() => setConnecting(true)}>
            {INTEGRATIONS_TEXTS.connect}
          </Button>
        ) : null}
      </div>
      <IntegrationsList
        integrations={integrations}
        filter={filter}
        connect={
          canConnect ? (
            <Button variant="outlined" onClick={() => setConnecting(true)}>
              {INTEGRATIONS_TEXTS.connectFirst}
            </Button>
          ) : null
        }
      />
      {/* Open until the person closes it: a refusal that takes the action away is read there. */}
      {connecting ? (
        <CreateIntegrationDialog
          organizationId={organizationId}
          onClose={() => setConnecting(false)}
        />
      ) : null}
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
  const allowed = allowedActionsOf(details.data);
  return organizationId !== null && allowed.has(SECTION_ACTION) ? (
    <FilteredIntegrations organizationId={organizationId} canConnect={allowed.has(CREATE_ACTION)} />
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
