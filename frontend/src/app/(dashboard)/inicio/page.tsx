import Typography from "@mui/material/Typography";
import type { Metadata } from "next";

import { HOME_TITLE } from "@/modules/home/components/HomeEmpty";
import { IntegrationStatusCards } from "@/modules/integrations/components/IntegrationStatusCards";
import { PendingInvitationsNotice } from "@/modules/tenancy/components/PendingInvitationsNotice";

export const metadata: Metadata = { title: "Inicio | Centro de Pagos Universal" };

// Inicio (07 §5.2): the integrations of the company with their state (SPEC-04 spec §14), whose own
// empty state keeps the page from ever being blank (AC-PLT-28), followed by the person's pending
// invitations (SPEC-02 spec §14, Q-121, Q-124): a member of one company may be invited to another
// and accepts it from here. Without invitations the notice renders nothing.
export default function HomePage() {
  return (
    <div className="tw-flex tw-flex-col tw-gap-4">
      <Typography component="h1" variant="h5">
        {HOME_TITLE}
      </Typography>
      <IntegrationStatusCards />
      <PendingInvitationsNotice />
    </div>
  );
}
