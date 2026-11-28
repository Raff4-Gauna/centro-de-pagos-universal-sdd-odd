"""A cash register ("Caja") of a branch over one integration (RN-INT-12, Q-220, design.md §5).

A ``TenantModel``: its manager fails closed and ``save()`` writes only in the active organization
(AC-TEN-07, AC-TEN-11). It keeps the opaque reference to the provider's point of sale (in Mercado
Pago, the POS) and how it got it (Q-411). The services decide what the database cannot, such as
"only over an **active** link" (RN-INT-12, Q-424); the constraints are the final net even if a
service fails (ADR-0002 §2):

- ``cash_register_link_same_org`` (migration ``0004``, ``RunSQL``): composite foreign key
  ``(organization_id, branch_id, integration_id) -> integrations_branchlink`` on
  ``branch_link_one_per_pair``: a register only exists over a link of its ``Branch`` with its
  integration, so all of them belong to one organization, also for a row written without the ORM
  (RN-INT-12, RN-INT-13, AC-INT-19, design.md §5.1). Django 5.2 cannot declare it;
- ``cash_register_unique_active_name``: among the active registers of one link a name appears once,
  without telling upper from lower case (Q-413 a));
- ``cash_register_unique_provider_ref``: the provider's reference once per integration, active or
  not (Q-413 a)). It leads with ``integration_id``, so the plain FK needs no index of its own;
- ``cash_register_name_not_blank``, ``cash_register_provider_ref_not_blank``,
  ``cash_register_origin_valid`` (created, imported or typed by hand) and
  ``cash_register_active_coherent`` (``deactivated_at`` exactly when inactive);
- ``cash_register_org_id_uniq``: ``(organization_id, id)``, the target of SPEC-06's composite key.

``cash_register_org_link_active`` serves the listing of one link. A register is never deleted
(``NoHardDeleteMixin``, Q-413 a)); its ``str`` and ``repr`` carry only the id.
"""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import ClassVar

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from apps.common.tenancy.models import NoHardDeleteMixin, TenantModel
from apps.integrations.models.integration import Integration
from apps.tenancy.models import Branch

NAME_MAX_LENGTH = 120
PROVIDER_REF_MAX_LENGTH = 128


class CashRegisterOrigin(StrEnum):
    """How the register got its provider reference (Q-411)."""

    CREATED = "created"
    IMPORTED = "imported"
    MANUAL = "manual"


class CashRegister(NoHardDeleteMixin, TenantModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="+")
    # Indexed by cash_register_unique_provider_ref, which leads with this column.
    integration = models.ForeignKey(
        Integration, on_delete=models.PROTECT, related_name="+", db_index=False
    )
    name = models.CharField(max_length=NAME_MAX_LENGTH)
    provider_ref = models.CharField(max_length=PROVIDER_REF_MAX_LENGTH)
    origin = models.CharField(max_length=16)
    is_active = models.BooleanField(default=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                F("organization"),
                F("branch"),
                F("integration"),
                Lower("name"),
                condition=Q(is_active=True),
                name="cash_register_unique_active_name",
            ),
            models.UniqueConstraint(
                fields=["integration", "provider_ref"], name="cash_register_unique_provider_ref"
            ),
            models.CheckConstraint(condition=~Q(name=""), name="cash_register_name_not_blank"),
            models.CheckConstraint(
                condition=~Q(provider_ref=""), name="cash_register_provider_ref_not_blank"
            ),
            models.CheckConstraint(
                condition=Q(origin__in=[origin.value for origin in CashRegisterOrigin]),
                name="cash_register_origin_valid",
            ),
            models.CheckConstraint(
                condition=Q(is_active=True, deactivated_at__isnull=True)
                | Q(is_active=False, deactivated_at__isnull=False),
                name="cash_register_active_coherent",
            ),
            models.UniqueConstraint(
                fields=["organization", "id"], name="cash_register_org_id_uniq"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=["organization", "branch", "integration", "is_active", "name"],
                name="cash_register_org_link_active",
            ),
        ]

    def __str__(self) -> str:
        """The id: a register in a log carries neither its name nor its provider reference."""
        return str(self.pk)
