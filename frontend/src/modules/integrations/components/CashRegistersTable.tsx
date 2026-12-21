"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Skeleton from "@mui/material/Skeleton";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { useEffect, useId, useRef, useState } from "react";

import { ErrorNotice } from "@/components/ErrorNotice";

import { type BranchLink, useBranchLinkAction } from "../hooks/useBranchLinks";
import {
  type CashRegister,
  type CashRegisterAction,
  changeCashRegister,
  type RegisterMode,
  useCashRegisters,
} from "../hooks/useCashRegisters";
import type { Integration } from "../hooks/useIntegrations";
import { registerRefusalOf } from "../lib/cash-register-errors";
import { registerModes, RENAME_MODES } from "../lib/cash-register-form";
import { CashRegisterDialog } from "./CashRegisterDialog";
import { ConfirmActionDialog } from "./ConfirmActionDialog";

// The cash registers of one active link (RF-INT-09, RN-INT-14, RN-INT-25, spec §14, design.md §3.9,
// §6.5), active or not. Every role reads them. "Crear caja" shows only with `cash_register.create`
// in the company's `allowed_actions` (Q-447 a), and the actions of each register are its own, never
// by role. Whether it is enabled is the backend's `is_usable`: the register, its branch, its link and
// its integration are active. It says nothing of the credentials, the account nor the provider, so it
// is not shown as "admits charges". What a new one needs active
// (Q-431 b), and its store at the provider (Q-442 a), disables the button and says why; the backend decides again.
//
// A link that stops being active takes the table away, not the open dialog: the answer that says so
// is being shown there.
export const CASH_REGISTERS_TEXTS = {
  title: "Cajas",
  create: "Crear caja",
  name: "Caja",
  status: "Estado",
  actions: "Acciones",
  active: "Activa",
  inactive: "Inactiva",
  usable: "Habilitada",
  notUsable:
    "No habilitada: tienen que estar activos la caja, la sucursal, el vínculo y la integración.",
  origins: {
    created: "Creada desde el Hub",
    imported: "Importada del proveedor",
    manual: "Referencia cargada a mano",
  },
  empty: "Este vínculo no tiene cajas.",
  loading: "Cargando las cajas",
  forbidden: "No tenés permiso para ver las cajas de esta sucursal.",
  branchInactive: "La sucursal está inactiva: reactivala para crear cajas.",
  integrationInactive: "La integración no está activa: no se le pueden crear cajas.",
  providerGone: "El proveedor de esta integración no está disponible: no se pueden crear cajas.",
  noStore:
    "Este vínculo no tiene un local en el proveedor: no se le pueden crear ni importar cajas.",
  edit: "Editar",
  deactivate: "Desactivar",
  reactivate: "Reactivar",
  deactivateTitle: "¿Desactivar la caja?",
  deactivateBody: (name: string) =>
    `"${name}" deja de admitir cobros nuevos. No se borra nada, ni acá ni en el proveedor, y se puede reactivar cuando quieras.`,
  reactivateTitle: "¿Reactivar la caja?",
  reactivateBody: (name: string) => `"${name}" vuelve con el mismo punto de venta del proveedor.`,
  created: "Caja creada.",
  renamed: "Caja actualizada.",
  deactivated: "Caja desactivada.",
  reactivated: "Caja reactivada.",
} as const;

const TEXTS = CASH_REGISTERS_TEXTS;

type Asked =
  | Readonly<{ kind: "form"; register: CashRegister | null; modes: readonly RegisterMode[] }>
  | Readonly<{ kind: CashRegisterAction; register: CashRegister }>;

function RegisterRow({
  register,
  hasActions,
  onAsk,
}: Readonly<{
  register: CashRegister;
  hasActions: boolean;
  onAsk: (kind: "form" | CashRegisterAction) => void;
}>) {
  const nameId = useId();
  const can = (action: string) => register.allowed_actions.includes(`cash_register.${action}`);
  return (
    <TableRow>
      <TableCell>
        <Typography id={nameId} variant="body2" className="tw-break-words">
          {register.name}
        </Typography>
        <Typography variant="caption" color="text.secondary" className="tw-break-all">
          {`${register.provider_ref} · ${TEXTS.origins[register.origin]}`}
        </Typography>
      </TableCell>
      <TableCell>
        <Chip
          size="small"
          color={register.is_active ? "success" : "default"}
          label={register.is_active ? TEXTS.active : TEXTS.inactive}
        />
        <Typography variant="caption" component="p">
          {register.is_usable ? TEXTS.usable : TEXTS.notUsable}
        </Typography>
      </TableCell>
      {hasActions ? (
        <TableCell align="right">
          {can("update") ? (
            <Button size="small" aria-describedby={nameId} onClick={() => onAsk("form")}>
              {TEXTS.edit}
            </Button>
          ) : null}
          {(["deactivate", "reactivate"] as const).filter(can).map((action) => (
            <Button
              key={action}
              size="small"
              color={action === "deactivate" ? "warning" : "primary"}
              aria-describedby={nameId}
              onClick={() => onAsk(action)}
            >
              {TEXTS[action]}
            </Button>
          ))}
        </TableCell>
      ) : null}
    </TableRow>
  );
}

function Registers({
  registers,
  onAsk,
}: Readonly<{ registers: readonly CashRegister[]; onAsk: (asked: Asked) => void }>) {
  const hasActions = registers.some(({ allowed_actions: actions }) => actions.length > 0);
  if (registers.length === 0) {
    return (
      <Typography variant="body2" color="text.secondary">
        {TEXTS.empty}
      </Typography>
    );
  }
  return (
    <TableContainer>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>{TEXTS.name}</TableCell>
            <TableCell>{TEXTS.status}</TableCell>
            {hasActions ? (
              <TableCell align="right">
                <span className="tw-sr-only">{TEXTS.actions}</span>
              </TableCell>
            ) : null}
          </TableRow>
        </TableHead>
        <TableBody>
          {registers.map((register) => (
            <RegisterRow
              key={register.id}
              register={register}
              hasActions={hasActions}
              onAsk={(kind) =>
                onAsk(
                  kind === "form" ? { kind, register, modes: RENAME_MODES } : { kind, register },
                )
              }
            />
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

function RegisterActionDialog({
  organizationId,
  link,
  register,
  action,
  onClose,
  onDone,
}: Readonly<{
  organizationId: string;
  link: BranchLink;
  register: CashRegister;
  action: CashRegisterAction;
  onClose: () => void;
  onDone: () => void;
}>) {
  const change = useBranchLinkAction(organizationId, link.integration_id, changeCashRegister);
  const deactivating = action === "deactivate";
  return (
    <ConfirmActionDialog
      title={deactivating ? TEXTS.deactivateTitle : TEXTS.reactivateTitle}
      body={(deactivating ? TEXTS.deactivateBody : TEXTS.reactivateBody)(register.name)}
      color={deactivating ? "warning" : "primary"}
      pending={change.pending}
      run={() => change.start({ registerId: register.id, action })}
      refusalOf={(error, afterUncertain) =>
        registerRefusalOf(error, "lifecycle", { afterUncertain })
      }
      onClose={onClose}
      onDone={onDone}
    />
  );
}

// Why a register cannot be created now; `null` if it can.
function blockedReason(
  branchActive: boolean,
  integration: Integration,
  { store_ref: store }: BranchLink,
): string | null {
  if (!branchActive) {
    return TEXTS.branchInactive;
  }
  if (integration.status !== "active") {
    return TEXTS.integrationInactive;
  }
  if (!integration.provider_available) {
    return TEXTS.providerGone;
  }
  // Creating and importing need the store at the provider; by hand, no (Q-442 a).
  return store === "" && !registerModes(integration).includes("manual") ? TEXTS.noStore : null;
}

export type CashRegistersTableProps = Readonly<{
  organizationId: string;
  link: BranchLink;
  branchActive: boolean;
  integration: Integration | undefined;
  // `cash_register.create` is in the company's `allowed_actions`.
  canCreate: boolean;
}>;

type SectionProps = CashRegistersTableProps &
  Readonly<{ done: string | null; onAsk: (asked: Asked) => void }>;

function RegistersSection({
  organizationId,
  link,
  branchActive,
  integration,
  canCreate,
  done,
  onAsk,
}: SectionProps) {
  const titleId = useId();
  const reasonId = useId();
  const doneRef = useRef<HTMLDivElement>(null);
  const query = useCashRegisters(organizationId, link.branch_id);
  const blocked = integration === undefined ? null : blockedReason(branchActive, integration, link);

  useEffect(() => {
    if (done !== null) {
      doneRef.current?.focus();
    }
  }, [done]);

  const forbidden = query.error?.status === 403;
  const registers = query.data?.filter(({ integration_id: id }) => id === link.integration_id);
  return (
    <section aria-labelledby={titleId} className="tw-flex tw-flex-col tw-gap-2">
      <div className="tw-flex tw-flex-wrap tw-items-center tw-justify-between tw-gap-2">
        <Typography id={titleId} component="h4" variant="subtitle2">
          {TEXTS.title}
        </Typography>
        {canCreate && integration !== undefined && registers !== undefined && !forbidden ? (
          <Button
            size="small"
            variant="outlined"
            disabled={blocked !== null}
            aria-describedby={blocked === null ? undefined : reasonId}
            onClick={() =>
              onAsk({ kind: "form", register: null, modes: registerModes(integration) })
            }
          >
            {TEXTS.create}
          </Button>
        ) : null}
      </div>
      {canCreate && blocked !== null && registers !== undefined && !forbidden ? (
        <Typography id={reasonId} variant="body2" color="text.secondary">
          {blocked}
        </Typography>
      ) : null}
      {done === null ? null : (
        <Alert ref={doneRef} severity="success" tabIndex={-1}>
          {done}
        </Alert>
      )}
      {forbidden ? <Typography variant="body2">{TEXTS.forbidden}</Typography> : null}
      {query.isError && !forbidden ? (
        <ErrorNotice
          message={query.error.title}
          onRetry={() => void query.refetch()}
          retrying={query.isFetching}
        />
      ) : null}
      {query.isPending ? (
        <div role="status" aria-busy="true" aria-label={TEXTS.loading}>
          <Skeleton variant="rectangular" height={64} />
        </div>
      ) : null}
      {registers === undefined || forbidden ? null : (
        <Registers registers={registers} onAsk={onAsk} />
      )}
    </section>
  );
}

export function CashRegistersTable(props: CashRegistersTableProps) {
  const { organizationId, link } = props;
  const [asked, setAsked] = useState<Asked | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const close = () => setAsked(null);
  const finish = (text: string) => {
    setAsked(null);
    setDone(text);
  };
  return (
    <>
      {link.is_active ? (
        <RegistersSection
          {...props}
          done={done}
          onAsk={(next) => {
            setDone(null);
            setAsked(next);
          }}
        />
      ) : null}
      {asked?.kind === "form" ? (
        <CashRegisterDialog
          organizationId={organizationId}
          link={link}
          register={asked.register}
          modes={asked.modes}
          onClose={close}
          onSaved={() => finish(asked.register === null ? TEXTS.created : TEXTS.renamed)}
        />
      ) : null}
      {asked === null || asked.kind === "form" ? null : (
        <RegisterActionDialog
          organizationId={organizationId}
          link={link}
          register={asked.register}
          action={asked.kind}
          onClose={close}
          onDone={() => finish(asked.kind === "deactivate" ? TEXTS.deactivated : TEXTS.reactivated)}
        />
      )}
    </>
  );
}
