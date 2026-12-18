import Chip, { type ChipProps } from "@mui/material/Chip";

import type { Integration } from "../hooks/useIntegrations";
import { CONNECTION_STATUS_LABELS } from "../lib/integration-labels";

// The connection status of an integration (RN-INT-21): always a text; the colour only goes with it.
type ConnectionStatus = Integration["connection_status"];

const CONNECTION_COLORS: Readonly<Record<ConnectionStatus, ChipProps["color"]>> = {
  unverified: "default",
  connected: "success",
  connection_error: "warning",
  credentials_invalid: "error",
};

export function ConnectionStatusChip({ status }: Readonly<{ status: ConnectionStatus }>) {
  return (
    <Chip size="small" color={CONNECTION_COLORS[status]} label={CONNECTION_STATUS_LABELS[status]} />
  );
}
