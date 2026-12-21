import type { Metadata } from "next";

import { BranchDetailScreen } from "@/modules/integrations/components/BranchDetailScreen";

export const metadata: Metadata = { title: "Sucursal | Centro de Pagos Universal" };

export default async function BranchDetailPage({
  params,
}: Readonly<{ params: Promise<{ id: string }> }>) {
  const { id } = await params;
  return <BranchDetailScreen branchId={id} />;
}
