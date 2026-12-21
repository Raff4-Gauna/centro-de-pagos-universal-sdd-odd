"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import MuiLink from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import type { ReactNode } from "react";

import { EmptyState } from "@/components/EmptyState";
import { ErrorNotice, RETRY_LABEL } from "@/components/ErrorNotice";
import { PageSkeleton } from "@/components/PageSkeleton";
import { useActiveOrganization } from "@/modules/tenancy/context/ActiveOrgProvider";
import { useBranch } from "@/modules/tenancy/hooks/useBranch";
import {
  allowedActionsOf,
  useCurrentOrganizationDetails,
} from "@/modules/tenancy/hooks/useCurrentOrganizationDetails";
import { BRANCHES_PATH, isBranchId } from "@/modules/tenancy/lib/branch-paths";

import { BranchLinksPanel } from "./BranchLinksPanel";
import { CardField } from "./IntegrationCard";

// Configuración → Sucursales y cajas → one branch (RF-INT-10, spec §14, design.md §3.9): its data,
// which SPEC-02's list edits, and its links with the integrations. Every role reads it. States:
// loading (skeleton), error ("Reintentar"), it does not exist (`404`, or an address that is no id:
// never asked) and no permission (`403`); until the company's actions are known nothing offers to
// link. The key per company and branch drops everything of the previous one on a change.
export const BRANCH_DETAIL_TEXTS = {
  title: "Sucursal",
  back: "Volver a Sucursales",
  code: "Código",
  address: "Dirección",
  status: "Estado",
  active: "Activa",
  inactive: "Inactiva",
  none: "—",
  forbidden: "No tenés permiso para ver esta sucursal",
  missing: "Esta sucursal no existe",
  missingDescription: "Puede ser de otra empresa o haber sido escrita mal en la dirección.",
  actionsUnknown: "No se pudo saber qué acciones podés hacer en esta empresa.",
} as const;

const TEXTS = BRANCH_DETAIL_TEXTS;
const CREATE_ACTION = "branch_link.create";
const CREATE_REGISTER_ACTION = "cash_register.create";
const CATALOG_ACTION = "integration_provider.list";

function Frame({ title, children }: Readonly<{ title: string; children: ReactNode }>) {
  return (
    <div className="tw-flex tw-flex-col tw-gap-4">
      <MuiLink component={NextLink} href={BRANCHES_PATH} className="tw-self-start">
        {TEXTS.back}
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
    <Frame title={TEXTS.title}>
      <EmptyState title={TEXTS.missing} description={TEXTS.missingDescription} />
    </Frame>
  );
}

function ActionsUnknown({
  details,
}: {
  details: ReturnType<typeof useCurrentOrganizationDetails>;
}) {
  return (
    <Alert
      severity="warning"
      action={
        <Button
          color="inherit"
          size="small"
          onClick={() => void details.refetch()}
          loading={details.isFetching}
        >
          {RETRY_LABEL}
        </Button>
      }
    >
      {TEXTS.actionsUnknown}
    </Alert>
  );
}

function DetailBody({
  organizationId,
  branchId,
}: Readonly<{ organizationId: string; branchId: string }>) {
  const details = useCurrentOrganizationDetails(organizationId);
  const query = useBranch(organizationId, branchId);
  const status = query.error?.status;
  if (status === 403) {
    return (
      <Frame title={TEXTS.title}>
        <EmptyState title={TEXTS.forbidden} />
      </Frame>
    );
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
  const branch = query.data;
  if (branch === undefined) {
    return notice === null ? (
      <PageSkeleton variant="detail" />
    ) : (
      <Frame title={TEXTS.title}>{notice}</Frame>
    );
  }
  const allowed = allowedActionsOf(details.data);
  return (
    <Frame title={branch.name}>
      {notice}
      {details.isError ? <ActionsUnknown details={details} /> : null}
      <dl className="tw-m-0 tw-flex tw-flex-col tw-gap-2">
        <CardField label={TEXTS.code}>
          <Typography variant="body2">{branch.code || TEXTS.none}</Typography>
        </CardField>
        <CardField label={TEXTS.address}>
          <Typography variant="body2">{branch.address || TEXTS.none}</Typography>
        </CardField>
        <CardField label={TEXTS.status}>
          <Chip
            size="small"
            color={branch.is_active ? "success" : "default"}
            label={branch.is_active ? TEXTS.active : TEXTS.inactive}
          />
        </CardField>
      </dl>
      <BranchLinksPanel
        organizationId={organizationId}
        branch={branch}
        canCreate={allowed.has(CREATE_ACTION)}
        canCreateRegister={allowed.has(CREATE_REGISTER_ACTION)}
        canReadCatalog={allowed.has(CATALOG_ACTION)}
      />
    </Frame>
  );
}

export function BranchDetailScreen({ branchId }: Readonly<{ branchId: string }>) {
  const { organizationId } = useActiveOrganization();
  if (!isBranchId(branchId)) {
    return <Missing />;
  }
  if (organizationId === null) {
    return <PageSkeleton variant="detail" />;
  }
  return (
    <DetailBody
      key={`${organizationId}/${branchId}`}
      organizationId={organizationId}
      branchId={branchId}
    />
  );
}
