"use client";

import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { type ReactNode, useId } from "react";

import type { BranchLink, BranchLinkAction } from "../hooks/useBranchLinks";
import type { Integration } from "../hooks/useIntegrations";
import { ENVIRONMENT_LABELS } from "../lib/integration-labels";
import type { FieldSpec } from "../lib/schema-to-zod";
import { CardField } from "./IntegrationCard";
import { SCHEMA_FIELDS_TEXTS } from "./SchemaFields";

// One link of the branch (RF-INT-10, design.md §3.9, §6.5), what every role reads: the integration,
// where the reference to the provider's store came from, and the data the adapter declares, named
// by its schema or, if the person's role does not read the catalog, as the backend names it. The
// button is the one the link's own `allowed_actions` bring (RN-INT-25). `children`, its cash
// registers, go at the end.
export const LINK_CARD_TEXTS = {
  status: "Vínculo",
  active: "Activo",
  inactive: "Desactivado",
  store: "Local en el proveedor",
  origins: {
    created: "Creado desde el Hub",
    imported: "Importado del proveedor",
    manual: "Referencia cargada a mano",
    none: "Sin referencia",
  },
  integrationGone: "Integración no disponible",
  integrationInactive: "No admite cobros nuevos: la integración no está activa.",
  deactivate: "Desactivar vínculo",
  reactivate: "Reactivar vínculo",
  empty: "Sin especificar",
} as const;

const TEXTS = LINK_CARD_TEXTS;

function plain(value: unknown): string {
  if (typeof value === "boolean") {
    return value ? SCHEMA_FIELDS_TEXTS.yes : SCHEMA_FIELDS_TEXTS.no;
  }
  return typeof value === "string" || typeof value === "number" ? String(value) : TEXTS.empty;
}

export type BranchLinkCardProps = Readonly<{
  link: BranchLink;
  integration: Integration | undefined;
  specs: readonly FieldSpec[];
  onAction: (action: BranchLinkAction) => void;
  children?: ReactNode;
}>;

export function BranchLinkCard({
  link,
  integration,
  specs,
  onAction,
  children,
}: BranchLinkCardProps) {
  const nameId = useId();
  const actions = (["deactivate", "reactivate"] as const).filter((action) =>
    link.allowed_actions.includes(`branch_link.${action}`),
  );
  return (
    <Paper
      component="li"
      variant="outlined"
      aria-labelledby={nameId}
      className="tw-flex tw-min-w-0 tw-flex-col tw-gap-3 tw-p-4"
    >
      <div>
        <Typography id={nameId} component="h3" variant="subtitle1" className="tw-break-words">
          {integration?.name ?? TEXTS.integrationGone}
        </Typography>
        {integration === undefined ? null : (
          <Typography variant="body2" color="text.secondary">
            {`${integration.provider_display_name} · ${ENVIRONMENT_LABELS[integration.environment]}`}
          </Typography>
        )}
      </div>
      <dl className="tw-m-0 tw-flex tw-flex-col tw-gap-2">
        <CardField label={TEXTS.status}>
          <Chip
            size="small"
            color={link.is_active ? "success" : "default"}
            label={link.is_active ? TEXTS.active : TEXTS.inactive}
          />
        </CardField>
        <CardField label={TEXTS.store}>
          <Typography variant="body2" className="tw-break-all">
            {[link.store_ref, TEXTS.origins[link.store_origin]].filter(Boolean).join(" · ")}
          </Typography>
        </CardField>
        {Object.entries(link.data).map(([name, value]) => (
          <CardField key={name} label={specs.find((spec) => spec.name === name)?.label ?? name}>
            <Typography variant="body2" className="tw-break-all">
              {plain(value)}
            </Typography>
          </CardField>
        ))}
      </dl>
      {integration !== undefined && integration.status !== "active" ? (
        <Typography variant="body2">{TEXTS.integrationInactive}</Typography>
      ) : null}
      {actions.map((action) => (
        <Button
          key={action}
          size="small"
          color={action === "deactivate" ? "warning" : "primary"}
          aria-describedby={nameId}
          className="tw-self-start"
          onClick={() => onAction(action)}
        >
          {TEXTS[action]}
        </Button>
      ))}
      {children}
    </Paper>
  );
}
