"""The links of the active organization (RF-INT-10, RN-INT-09, RN-INT-25, design.md §3.3, §6.1).

Every read goes through ``BranchLink.objects.for_tenant(ctx)``: a link of another organization is
never found nor listed (AC-INT-20).

- ``list_links(ctx, branch_id=, integration_id=, is_active=)``: every link of the organization,
  active or not, or only those of one ``Branch``, one integration or one state. A filter that names
  a ``Branch`` or an integration of another organization is the ``404 not_found`` of one that does
  not exist (design.md §6.1), never an empty page: it goes through ``get_branch`` and
  ``get_integration``, the same lookups the services use (RN-INT-13). Ordered by creation, then id,
  so a page never repeats or skips one.
- ``get_link(ctx, link_id)``: one link, active or not, or ``404 not_found`` with the same body for
  one of another organization and one that does not exist (RN-INT-09).

Both bring the link's integration in the same query (``select_related``): its representation reads
the provider code to carry ``data`` to the current schema (design.md §12.8), and a page must not
cost one more query per link.
"""

from __future__ import annotations

import uuid

from django.db.models import QuerySet
from rest_framework.exceptions import NotFound

from apps.common.tenancy.context import TenantContext
from apps.integrations.models import BranchLink
from apps.integrations.selectors.integrations import get_integration
from apps.tenancy.selectors.branches import get_branch

BRANCH_LINK_NOT_FOUND = "El vínculo no existe."


def list_links(
    ctx: TenantContext,
    *,
    branch_id: uuid.UUID | None = None,
    integration_id: uuid.UUID | None = None,
    is_active: bool | None = None,
) -> QuerySet[BranchLink]:
    links = BranchLink.objects.for_tenant(ctx).select_related("integration")
    if branch_id is not None:
        links = links.filter(branch=get_branch(ctx, branch_id))
    if integration_id is not None:
        links = links.filter(integration=get_integration(ctx, integration_id))
    if is_active is not None:
        links = links.filter(is_active=is_active)
    return links.order_by("created_at", "id")


def get_link(ctx: TenantContext, link_id: uuid.UUID) -> BranchLink:
    link = (
        BranchLink.objects.for_tenant(ctx).select_related("integration").filter(pk=link_id).first()
    )
    if link is None:
        raise NotFound(BRANCH_LINK_NOT_FOUND)
    return link
