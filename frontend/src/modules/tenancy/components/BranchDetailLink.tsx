import MuiLink from "@mui/material/Link";
import NextLink from "next/link";

import type { Branch } from "../hooks/useBranches";
import { branchPath } from "../lib/branch-paths";

// The name of a branch, linked to its detail: its data and its links with the integrations
// (SPEC-04 RF-INT-10, design.md §3.9). Every role reads it, so it does not depend on an action.
export function BranchDetailLink({ branch }: Readonly<{ branch: Branch }>) {
  return (
    <MuiLink component={NextLink} href={branchPath(branch.id)}>
      {branch.name}
    </MuiLink>
  );
}
