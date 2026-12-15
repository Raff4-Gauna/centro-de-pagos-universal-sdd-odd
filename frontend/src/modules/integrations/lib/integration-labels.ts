import type { components } from "@/types/api";

// How the UI names the codes of an integration's summary (RN-INT-20, RN-INT-21). Typed over the
// generated enums: a new code in the contract does not compile until it gets its label. No text
// names a provider: what each one can do comes from its capabilities.
type Schemas = components["schemas"];

export const ENVIRONMENT_LABELS: Readonly<Record<Schemas["EnvironmentEnum"], string>> = {
  test: "Pruebas",
  production: "Producción",
};

export const INTEGRATION_STATUS_LABELS: Readonly<Record<Schemas["IntegrationStatusEnum"], string>> =
  {
    active: "Activa",
    inactive: "Inactiva",
    disconnected: "Desconectada",
  };

export const CONNECTION_STATUS_LABELS: Readonly<
  Record<Schemas["IntegrationConnectionStatusEnum"], string>
> = {
  unverified: "Sin verificar",
  connected: "Conectada",
  connection_error: "Error de conexión",
  credentials_invalid: "Credenciales inválidas",
};

export const CAPABILITY_LABELS: Readonly<Record<Schemas["CapabilityEnum"], string>> = {
  qr_payment: "Cobro con QR",
  pos_payment: "Cobro con terminal",
  payment_status: "Consulta de pagos",
  cancel_charge: "Cancelación de cobros",
  refund: "Devoluciones",
  webhooks: "Notificaciones del proveedor",
  pos_management: "Gestión de cajas",
};
