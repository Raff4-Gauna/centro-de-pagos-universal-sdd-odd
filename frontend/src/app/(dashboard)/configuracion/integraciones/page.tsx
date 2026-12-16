import type { Metadata } from "next";

import { IntegrationsScreen } from "@/modules/integrations/components/IntegrationsScreen";

export const metadata: Metadata = { title: "Integraciones | Centro de Pagos Universal" };

export default function IntegrationsPage() {
  return <IntegrationsScreen />;
}
