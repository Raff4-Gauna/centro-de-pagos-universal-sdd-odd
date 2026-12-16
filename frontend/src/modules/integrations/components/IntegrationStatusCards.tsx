"use client";

import Chip from "@mui/material/Chip";
import Typography from "@mui/material/Typography";
import { useId } from "react";

import { EmptyState } from "@/components/EmptyState";
import { ErrorNotice } from "@/components/ErrorNotice";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";

import { type Integration, useIntegrations } from "../hooks/useIntegrations";
import { CAPABILITY_LABELS } from "../lib/integration-labels";
import {
  CARD_TEXTS,
  CardField,
  IntegrationCard,
  IntegrationCardGrid,
  IntegrationCardsSkeleton,
} from "./IntegrationCard";

// Inicio (RF-INT-03, spec §14, design.md §3.9, 07 §5.2): one card per active or inactive
// integration of the active company (a disconnected one is seen only in Configuración, Q-445 a),
// with the summary every role reads (RN-INT-20): name, provider, environment, activity, connection
// and capabilities. `management` (owner and admin) is never shown here. Every state is a text; the
// colour only goes with it. "Último evento" comes with SPEC-07, and no card links to screens that
// do not exist yet.
export const STATUS_CARDS_TEXTS = {
  ...CARD_TEXTS,
  title: "Integraciones",
  capabilities: "Capacidades",
  noCapabilities: "Sin capacidades disponibles",
  loading: "Cargando integraciones",
  empty: "Todavía no conectaste ningún proveedor",
  emptyDescription: "Acá vas a ver el estado de las integraciones de tu empresa.",
  forbidden: "No tenés permiso para ver las integraciones",
} as const;

export const STATUS_CARDS_SKELETONS = 3;

function StatusCard({ integration }: Readonly<{ integration: Integration }>) {
  const { capabilities } = integration;
  return (
    <IntegrationCard integration={integration} heading="h3">
      <CardField label={STATUS_CARDS_TEXTS.capabilities}>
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
      </CardField>
    </IntegrationCard>
  );
}

function StatusCardsBody() {
  const { organizationId } = useActiveOrganization();
  const integrations = useIntegrations(organizationId);
  if (integrations.isPending) {
    return (
      <IntegrationCardsSkeleton label={STATUS_CARDS_TEXTS.loading} count={STATUS_CARDS_SKELETONS} />
    );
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
    <IntegrationCardGrid>
      {shown.map((integration) => (
        <StatusCard key={integration.id} integration={integration} />
      ))}
    </IntegrationCardGrid>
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
