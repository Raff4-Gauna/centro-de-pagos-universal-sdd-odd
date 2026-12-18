import Chip from "@mui/material/Chip";
import MuiLink from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Skeleton from "@mui/material/Skeleton";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { type ReactNode, useId } from "react";

import type { Integration } from "../hooks/useIntegrations";
import { ENVIRONMENT_LABELS, INTEGRATION_STATUS_LABELS } from "../lib/integration-labels";
import { ConnectionStatusChip } from "./ConnectionStatusChip";

// One integration as a card (spec §14, design.md §3.9): name, provider, environment, activity and
// connection, what every role may read (RN-INT-20). Inicio and Configuración → Integraciones
// share it; each one adds its own fields as `children` (`CardField`). With `href` the name links to
// the detail (only Configuración, owner's and admin's). The detail reuses `CardField` and the chips.
export const CARD_TEXTS = {
  status: "Estado",
  connection: "Conexión",
  providerUnavailable: "Proveedor no disponible: no admite cobros nuevos.",
} as const;

const GRID = "tw-grid tw-grid-cols-1 tw-gap-4 sm:tw-grid-cols-2 lg:tw-grid-cols-3";

export function CardField({ label, children }: Readonly<{ label: string; children: ReactNode }>) {
  return (
    <div className="tw-flex tw-flex-wrap tw-items-center tw-gap-2">
      <Typography component="dt" variant="body2" color="text.secondary">
        {label}
      </Typography>
      <dd className="tw-m-0 tw-flex tw-flex-wrap tw-gap-1">{children}</dd>
    </div>
  );
}

export function ActivityChip({ status }: Readonly<{ status: Integration["status"] }>) {
  return (
    <Chip
      size="small"
      color={status === "active" ? "success" : "default"}
      label={INTEGRATION_STATUS_LABELS[status]}
    />
  );
}

export function IntegrationCard({
  integration,
  heading,
  href,
  children,
}: Readonly<{
  integration: Integration;
  // The level of the name, the one below the title of the place that lists the cards.
  heading: "h2" | "h3";
  href?: string;
  children?: ReactNode;
}>) {
  const nameId = useId();
  return (
    <Paper
      component="li"
      variant="outlined"
      aria-labelledby={nameId}
      className="tw-flex tw-min-w-0 tw-flex-col tw-gap-3 tw-p-4"
    >
      <div>
        <Typography id={nameId} component={heading} variant="subtitle1" className="tw-break-words">
          {href === undefined ? (
            integration.name
          ) : (
            <MuiLink component={NextLink} href={href}>
              {integration.name}
            </MuiLink>
          )}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {`${integration.provider_display_name} · ${ENVIRONMENT_LABELS[integration.environment]}`}
        </Typography>
      </div>
      <dl className="tw-m-0 tw-flex tw-flex-col tw-gap-2">
        <CardField label={CARD_TEXTS.status}>
          <ActivityChip status={integration.status} />
        </CardField>
        <CardField label={CARD_TEXTS.connection}>
          <ConnectionStatusChip status={integration.connection_status} />
        </CardField>
        {children}
      </dl>
      {integration.provider_available ? null : (
        <Typography variant="body2">{CARD_TEXTS.providerUnavailable}</Typography>
      )}
    </Paper>
  );
}

export function IntegrationCardGrid({ children }: Readonly<{ children: ReactNode }>) {
  return (
    // `role`: Safari drops the list semantics of a `ul` without markers.
    <ul role="list" className={`tw-m-0 tw-list-none tw-p-0 ${GRID}`}>
      {children}
    </ul>
  );
}

export function IntegrationCardsSkeleton({
  label,
  count,
}: Readonly<{ label: string; count: number }>) {
  return (
    <div role="status" aria-busy="true" aria-label={label} className={GRID}>
      {Array.from({ length: count }, (_, index) => (
        <Skeleton key={index} variant="rectangular" height={176} data-skeleton="card" />
      ))}
    </div>
  );
}
