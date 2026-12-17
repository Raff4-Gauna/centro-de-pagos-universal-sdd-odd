"use client";

import List from "@mui/material/List";
import ListItem from "@mui/material/ListItem";
import ListItemButton from "@mui/material/ListItemButton";
import ListItemText from "@mui/material/ListItemText";
import MenuItem from "@mui/material/MenuItem";
import Skeleton from "@mui/material/Skeleton";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type ReactNode, useEffect, useRef } from "react";
import { type Control, Controller } from "react-hook-form";

import { EmptyState } from "@/components/EmptyState";
import { ErrorNotice } from "@/components/ErrorNotice";

import { type Provider, useProviderCatalog } from "../hooks/useProviderCatalog";
import type { ConnectionOutput, ConnectionValues } from "../lib/create-integration-form";
import { ENVIRONMENT_LABELS } from "../lib/integration-labels";
import { SchemaFields } from "./SchemaFields";

// The three steps of "Conectar proveedor" (spec §14 "Alta", design.md §3.9): provider of the
// catalog, name and environment, and the fields its adapter declares. Nothing here knows a
// provider: names, environments and fields come from the catalog. Each step takes the focus on its
// heading, so it is announced and the keyboard starts there.
export const STEP_TEXTS = {
  provider: "Paso 1 de 3: elegí el proveedor",
  details: "Paso 2 de 3: nombre y ambiente",
  fields: (provider: string) => `Paso 3 de 3: datos de ${provider}`,
  loading: "Cargando proveedores",
  noProviders: "No hay proveedores disponibles para conectar",
  forbidden: "No tenés permiso para ver los proveedores",
  name: "Nombre",
  nameHelp: "Para distinguirla de otras integraciones de la empresa.",
  environment: "Ambiente",
  credentials: "Credenciales",
  configuration: "Configuración",
  secrets: "Los datos secretos se guardan cifrados y no se vuelven a mostrar.",
  noFields: "Este proveedor no pide más datos.",
} as const;

const SKELETON_ROWS = 3;

export function FocusedHeading({ children }: Readonly<{ children: ReactNode }>) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => ref.current?.focus(), []);
  return (
    <Typography
      ref={ref}
      component="h3"
      variant="subtitle1"
      tabIndex={-1}
      className="focus:tw-outline-none"
    >
      {children}
    </Typography>
  );
}

function ProviderList({
  catalog,
  onPick,
}: Readonly<{
  catalog: ReturnType<typeof useProviderCatalog>;
  onPick: (provider: Provider) => void;
}>) {
  if (catalog.isPending) {
    return (
      <div role="status" aria-busy="true" aria-label={STEP_TEXTS.loading}>
        {Array.from({ length: SKELETON_ROWS }, (_, row) => (
          <Skeleton key={row} variant="rounded" height={48} className="tw-mb-2" />
        ))}
      </div>
    );
  }
  if (catalog.isError) {
    return catalog.error.status === 403 ? (
      <EmptyState title={STEP_TEXTS.forbidden} />
    ) : (
      <ErrorNotice
        message={catalog.error.title}
        onRetry={() => void catalog.refetch()}
        retrying={catalog.isFetching}
      />
    );
  }
  if (catalog.data.length === 0) {
    return <EmptyState title={STEP_TEXTS.noProviders} />;
  }
  return (
    <List>
      {catalog.data.map((provider) => (
        <ListItem key={provider.provider_code} disablePadding>
          <ListItemButton component="button" type="button" onClick={() => onPick(provider)}>
            <ListItemText primary={provider.display_name} />
          </ListItemButton>
        </ListItem>
      ))}
    </List>
  );
}

export function ProviderStep({
  organizationId,
  onPick,
}: Readonly<{ organizationId: string; onPick: (provider: Provider) => void }>) {
  const catalog = useProviderCatalog(organizationId);
  return (
    <>
      <FocusedHeading>{STEP_TEXTS.provider}</FocusedHeading>
      <ProviderList catalog={catalog} onPick={onPick} />
    </>
  );
}

type FormStepProps = Readonly<{
  provider: Provider;
  control: Control<ConnectionValues, unknown, ConnectionOutput>;
}>;

export function DetailsStep({ provider, control }: FormStepProps) {
  return (
    <>
      <FocusedHeading>{STEP_TEXTS.details}</FocusedHeading>
      <Controller
        name="name"
        control={control}
        render={({ field: { ref, ...field }, fieldState }) => (
          <TextField
            {...field}
            inputRef={ref}
            autoComplete="off"
            label={STEP_TEXTS.name}
            required
            error={fieldState.error !== undefined}
            helperText={fieldState.error?.message ?? STEP_TEXTS.nameHelp}
            margin="dense"
            fullWidth
          />
        )}
      />
      <Controller
        name="environment"
        control={control}
        render={({ field: { ref, ...field }, fieldState }) => (
          <TextField
            {...field}
            select
            inputRef={ref}
            label={STEP_TEXTS.environment}
            required
            error={fieldState.error !== undefined}
            helperText={fieldState.error?.message}
            fullWidth
          >
            {provider.environments.map((environment) => (
              <MenuItem key={environment} value={environment}>
                {ENVIRONMENT_LABELS[environment]}
              </MenuItem>
            ))}
          </TextField>
        )}
      />
    </>
  );
}

export function FieldsStep({
  provider,
  control,
  disabled,
}: FormStepProps & Readonly<{ disabled: boolean }>) {
  const { credentials, configuration } = provider.fields;
  const sections = [
    { section: "credentials", title: STEP_TEXTS.credentials, fields: credentials },
    { section: "configuration", title: STEP_TEXTS.configuration, fields: configuration },
  ].filter(({ fields }) => fields.length > 0);
  return (
    <>
      <FocusedHeading>{STEP_TEXTS.fields(provider.display_name)}</FocusedHeading>
      {sections.length === 0 ? (
        <Typography variant="body2">{STEP_TEXTS.noFields}</Typography>
      ) : null}
      {sections.map(({ section, title, fields }) => (
        <div key={section} role="group" aria-label={title} className="tw-flex tw-flex-col">
          <Typography component="h4" variant="subtitle2">
            {title}
          </Typography>
          <SchemaFields fields={fields} control={control} section={section} disabled={disabled} />
        </div>
      ))}
      {credentials.some(({ secret }) => secret) ? (
        <Typography variant="body2" color="text.secondary">
          {STEP_TEXTS.secrets}
        </Typography>
      ) : null}
    </>
  );
}
