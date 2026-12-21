"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useEffect, useId, useRef, useState } from "react";

import { EmptyState } from "@/components/EmptyState";
import { ErrorNotice } from "@/components/ErrorNotice";
import type { Branch } from "@/modules/tenancy/hooks/useBranches";

import {
  type BranchLink,
  type BranchLinkAction,
  changeBranchLink,
  useBranchLinkAction,
  useBranchLinks,
} from "../hooks/useBranchLinks";
import { type Integration, useIntegrations } from "../hooks/useIntegrations";
import { useProviderCatalog } from "../hooks/useProviderCatalog";
import { linkRefusalOf } from "../lib/branch-link-errors";
import { BranchLinkCard, LINK_CARD_TEXTS } from "./BranchLinkCard";
import { BranchLinkDialog } from "./BranchLinkDialog";
import { CashRegistersTable } from "./CashRegistersTable";
import { ConfirmActionDialog } from "./ConfirmActionDialog";
import { IntegrationCardGrid, IntegrationCardsSkeleton } from "./IntegrationCard";

// The links of a branch with the integrations, active or not (RF-INT-10, RN-INT-23, RN-INT-25, spec
// §14, design.md §3.9). Every role reads them. "Vincular integración" shows only with
// `branch_link.create` in the company's `allowed_actions` (Q-447 a), never by role; deactivating
// and reactivating, only if the link's own bring them. On an inactive branch nothing can be linked
// (Q-431 b): the button is disabled and says why; the backend decides again. There is one link per
// integration, also deactivated (Q-429), so only the ones without a link are offered.
export const BRANCH_LINKS_TEXTS = {
  ...LINK_CARD_TEXTS,
  title: "Integraciones vinculadas",
  create: "Vincular integración",
  branchInactive: "La sucursal está inactiva: reactivala para vincularla con una integración.",
  empty: "Esta sucursal no está vinculada con ninguna integración",
  loading: "Cargando los vínculos",
  forbidden: "No tenés permiso para ver los vínculos de esta sucursal",
  linked: "Integración vinculada con la sucursal.",
  deactivateTitle: "¿Desactivar el vínculo?",
  deactivateBody:
    "La sucursal deja de admitir cobros nuevos con esta integración, también en sus cajas. No se borra nada, ni acá ni en el proveedor, y se puede reactivar cuando quieras.",
  reactivateTitle: "¿Reactivar el vínculo?",
  reactivateBody: "El vínculo vuelve a estar activo, con el mismo local del proveedor.",
  deactivated: "Vínculo desactivado.",
  reactivated: "Vínculo reactivado.",
} as const;

const TEXTS = BRANCH_LINKS_TEXTS;
const CONFIRMATIONS = {
  deactivate: { title: TEXTS.deactivateTitle, body: TEXTS.deactivateBody, color: "warning" },
  reactivate: { title: TEXTS.reactivateTitle, body: TEXTS.reactivateBody, color: "primary" },
} as const;

export type BranchLinksPanelProps = Readonly<{
  organizationId: string;
  branch: Branch;
  // `branch_link.create`, `cash_register.create` and `integration_provider.list` are in the
  // company's `allowed_actions`.
  canCreate: boolean;
  canCreateRegister: boolean;
  canReadCatalog: boolean;
}>;

type Asked = Readonly<{ link: BranchLink; action: BranchLinkAction }>;

function LinkActionDialog({
  organizationId,
  asked: { link, action },
  onClose,
  onDone,
}: Readonly<{
  organizationId: string;
  asked: Asked;
  onClose: () => void;
  onDone: () => void;
}>) {
  const change = useBranchLinkAction(organizationId, link.integration_id, changeBranchLink);
  return (
    <ConfirmActionDialog
      {...CONFIRMATIONS[action]}
      pending={change.pending}
      run={() => change.start({ linkId: link.id, action })}
      refusalOf={(error, afterUncertain) => linkRefusalOf(error, "lifecycle", { afterUncertain })}
      onClose={onClose}
      onDone={onDone}
    />
  );
}

type Loaded = Readonly<{ links: readonly BranchLink[]; integrations: readonly Integration[] }>;

function LinkCards({
  organizationId,
  branch,
  canCreateRegister,
  canReadCatalog,
  links,
  integrations,
  onAsk,
}: Loaded &
  Omit<BranchLinksPanelProps, "canCreate"> &
  Readonly<{ onAsk: (asked: Asked) => void }>) {
  const catalog = useProviderCatalog(canReadCatalog ? organizationId : null);
  if (links.length === 0) {
    return <EmptyState title={TEXTS.empty} />;
  }
  return (
    <IntegrationCardGrid>
      {links.map((link) => {
        const integration = integrations.find(({ id }) => id === link.integration_id);
        const provider = catalog.data?.find(
          ({ provider_code: code }) => code === integration?.provider_code,
        );
        return (
          <BranchLinkCard
            key={link.id}
            link={link}
            integration={integration}
            specs={provider?.fields.branch_link ?? []}
            onAction={(action) => onAsk({ link, action })}
          >
            <CashRegistersTable
              organizationId={organizationId}
              link={link}
              branchActive={branch.is_active}
              integration={integration}
              canCreate={canCreateRegister}
            />
          </BranchLinkCard>
        );
      })}
    </IntegrationCardGrid>
  );
}

export function BranchLinksPanel({
  organizationId,
  branch,
  canCreate,
  canCreateRegister,
  canReadCatalog,
}: BranchLinksPanelProps) {
  const titleId = useId();
  const reasonId = useId();
  const doneRef = useRef<HTMLDivElement>(null);
  const links = useBranchLinks(organizationId, branch.id);
  const integrations = useIntegrations(organizationId);
  const [creating, setCreating] = useState(false);
  const [asked, setAsked] = useState<Asked | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const loaded: Loaded | null =
    links.data === undefined || integrations.data === undefined
      ? null
      : { links: links.data, integrations: integrations.data };

  useEffect(() => {
    if (done !== null) {
      doneRef.current?.focus();
    }
  }, [done]);

  if (links.error?.status === 403) {
    return <EmptyState title={TEXTS.forbidden} />;
  }
  const failed = links.isError ? links : integrations.isError ? integrations : null;
  return (
    <section aria-labelledby={titleId} className="tw-flex tw-flex-col tw-gap-3">
      <div className="tw-flex tw-flex-wrap tw-items-center tw-justify-between tw-gap-3">
        <Typography id={titleId} component="h2" variant="h6">
          {TEXTS.title}
        </Typography>
        {canCreate && loaded !== null ? (
          <Button
            variant="contained"
            disabled={!branch.is_active}
            aria-describedby={branch.is_active ? undefined : reasonId}
            onClick={() => {
              setDone(null);
              setCreating(true);
            }}
          >
            {TEXTS.create}
          </Button>
        ) : null}
      </div>
      {canCreate && loaded !== null && !branch.is_active ? (
        <Typography id={reasonId} variant="body2" color="text.secondary">
          {TEXTS.branchInactive}
        </Typography>
      ) : null}
      {done === null ? null : (
        <Alert ref={doneRef} severity="success" tabIndex={-1}>
          {done}
        </Alert>
      )}
      {failed === null ? null : (
        <ErrorNotice
          message={failed.error.title}
          onRetry={() => {
            for (const query of [links, integrations]) {
              if (query.isError) void query.refetch();
            }
          }}
          retrying={links.isFetching || integrations.isFetching}
        />
      )}
      {loaded === null ? (
        failed === null ? (
          <IntegrationCardsSkeleton label={TEXTS.loading} count={3} />
        ) : null
      ) : (
        <LinkCards
          {...loaded}
          organizationId={organizationId}
          branch={branch}
          canCreateRegister={canCreateRegister}
          canReadCatalog={canReadCatalog}
          onAsk={(next) => {
            setDone(null);
            setAsked(next);
          }}
        />
      )}
      {creating && loaded !== null ? (
        <BranchLinkDialog
          organizationId={organizationId}
          branchId={branch.id}
          integrations={loaded.integrations.filter(
            ({ id, status, provider_available: available }) =>
              status === "active" &&
              available &&
              !loaded.links.some((link) => link.integration_id === id),
          )}
          onClose={() => setCreating(false)}
          onLinked={() => {
            setCreating(false);
            setDone(TEXTS.linked);
          }}
        />
      ) : null}
      {asked === null ? null : (
        <LinkActionDialog
          organizationId={organizationId}
          asked={asked}
          onClose={() => setAsked(null)}
          onDone={() => {
            setAsked(null);
            setDone(asked.action === "deactivate" ? TEXTS.deactivated : TEXTS.reactivated);
          }}
        />
      )}
    </section>
  );
}
