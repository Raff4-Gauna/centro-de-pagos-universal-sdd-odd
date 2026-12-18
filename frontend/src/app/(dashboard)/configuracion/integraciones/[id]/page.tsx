import type { Metadata } from "next";

import { IntegrationDetailScreen } from "@/modules/integrations/components/IntegrationDetailScreen";

export const metadata: Metadata = { title: "Integración | Centro de Pagos Universal" };

export default async function IntegrationDetailPage({
  params,
}: Readonly<{ params: Promise<{ id: string }> }>) {
  const { id } = await params;
  return <IntegrationDetailScreen integrationId={id} />;
}
