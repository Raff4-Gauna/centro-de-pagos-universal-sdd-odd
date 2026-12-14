"""What admits a new charge, for SPEC-06 (RF-INT-11, RN-INT-26, design.md §3.7).

**Integration.** It is usable when it is active, its account is known and confirmed
(RN-INT-19, Q-430), the provider did not refuse its credentials (``credentials_invalid``, Q-440 a)),
its provider is available (registered and with its flag on, Q-422 a)) and its adapter declares the
capability asked for. ``connection_error`` is usable: it may be transient (Q-440 a)).

- ``integration_not_usable_reason(integration, any_of)``: the first condition that fails, in that
  order, or ``None``; one of the capabilities in ``any_of`` is enough. The one place with the
  conditions: the lock of a new charge (``selectors/locks.py``) asks it again on the locked row.
- ``get_usable_integration(ctx, integration_id, capability)``: ``UsableIntegration``, or
  ``IntegrationNotUsable(reason)``; another organization's is ``404 not_found`` (RN-INT-09). It
  reads without a lock: SPEC-06 still takes ``lock_integration_for_new_charge``.

**Cash register.** A register is usable for a new charge when it is active, it belongs to the
integration of the charge, its ``Branch`` is active and the link of that ``Branch`` with that
integration is active (RN-INT-26, Q-424). The integration must also be active: a register over an
integration that was deactivated or disconnected after the link was created is not usable until it
is active again (RN-INT-14, AC-INT-46). The rest about the integration is
``get_usable_integration``'s question, not this one: SPEC-06 asks both.

Deactivating a link or a ``Branch`` never changes the state of its registers (RN-INT-14, AC-INT-40):
they stay active and stop being usable; reactivating them makes the registers usable again
(AC-INT-43). None of this limits the system processes over existing charges (RN-INT-15): they
never ask this selector.

- ``not_usable_reason(register, integration_id)``: the first condition that fails, in the order
  above, or ``None``. ``register`` comes from ``selectors/cash_registers.py``, which brings its
  ``Branch``, its integration and whether its link is active in the same query. The API's
  ``is_usable`` is this with the register's own integration (design.md §6.5): the UI never decides.
- ``get_usable_cash_register(ctx, cash_register_id, integration_id)``: the register, or
  ``CashRegisterNotUsable(reason)``; a register of another organization is the ``404 not_found`` of
  one that does not exist (RN-INT-09).
"""

from __future__ import annotations

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum

from apps.common.tenancy.context import TenantContext
from apps.integrations.domain.connection import IntegrationConnectionStatus
from apps.integrations.domain.lifecycle import IntegrationStatus
from apps.integrations.engine import Capability
from apps.integrations.models import CashRegister, Integration
from apps.integrations.selectors.cash_registers import LINK_IS_ACTIVE, get_cash_register
from apps.integrations.selectors.catalog import enabled_provider
from apps.integrations.selectors.integrations import get_integration


class IntegrationNotUsableReason(StrEnum):
    """Why an integration admits no new charge (RN-INT-26, design.md §3.7)."""

    INACTIVE = "inactive"  # disconnected too
    UNKNOWN_ACCOUNT = "unknown_account"
    ACCOUNT_UNCONFIRMED = "account_unconfirmed"
    CREDENTIALS_INVALID = "credentials_invalid"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    CAPABILITY_NOT_SUPPORTED = "capability_not_supported"
    # Only ``provider_session``: the set is no longer the one of the ``NewChargeLock`` (T-INT-36).
    CREDENTIALS_CHANGED = "credentials_changed"


class IntegrationNotUsable(Exception):  # noqa: N818 - the name design.md §3.7 publishes
    """The integration exists in the organization but admits no new charge (RN-INT-26)."""

    def __init__(self, reason: IntegrationNotUsableReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class UsableIntegration:
    """An integration that admitted a new charge when it was read."""

    integration_id: uuid.UUID
    provider_code: str
    environment: str


def integration_not_usable_reason(
    integration: Integration, any_of: Collection[Capability]
) -> IntegrationNotUsableReason | None:
    if integration.status != IntegrationStatus.ACTIVE.value:
        return IntegrationNotUsableReason.INACTIVE
    if integration.account_id is None:
        return IntegrationNotUsableReason.UNKNOWN_ACCOUNT
    if integration.account_unconfirmed:
        return IntegrationNotUsableReason.ACCOUNT_UNCONFIRMED
    if integration.connection_status == IntegrationConnectionStatus.CREDENTIALS_INVALID.value:
        return IntegrationNotUsableReason.CREDENTIALS_INVALID
    adapter_cls = enabled_provider(integration.provider_code)
    if adapter_cls is None:
        return IntegrationNotUsableReason.PROVIDER_UNAVAILABLE
    if adapter_cls.capabilities.isdisjoint(any_of):
        return IntegrationNotUsableReason.CAPABILITY_NOT_SUPPORTED
    return None


def get_usable_integration(
    ctx: TenantContext, integration_id: uuid.UUID, capability: Capability
) -> UsableIntegration:
    integration = get_integration(ctx, integration_id)
    reason = integration_not_usable_reason(integration, {Capability(capability)})
    if reason is not None:
        raise IntegrationNotUsable(reason)
    return UsableIntegration(
        integration_id=integration.pk,
        provider_code=integration.provider_code,
        environment=integration.environment,
    )


class CashRegisterNotUsableReason(StrEnum):
    """Why a register admits no new charge, one per condition of RN-INT-26."""

    INACTIVE = "inactive"
    OTHER_INTEGRATION = "other_integration"
    BRANCH_INACTIVE = "branch_inactive"
    BRANCH_LINK_INACTIVE = "branch_link_inactive"
    INTEGRATION_INACTIVE = "integration_inactive"


class CashRegisterNotUsable(Exception):  # noqa: N818 - the name design.md §3.7 publishes
    """The register exists in the organization but admits no new charge (RN-INT-26)."""

    def __init__(self, reason: CashRegisterNotUsableReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


_R = CashRegisterNotUsableReason


def not_usable_reason(
    register: CashRegister, integration_id: uuid.UUID
) -> CashRegisterNotUsableReason | None:
    if not register.is_active:
        return _R.INACTIVE
    if register.integration_id != integration_id:
        return _R.OTHER_INTEGRATION
    if not register.branch.is_active:
        return _R.BRANCH_INACTIVE
    if not getattr(register, LINK_IS_ACTIVE):
        return _R.BRANCH_LINK_INACTIVE
    if register.integration.status != IntegrationStatus.ACTIVE.value:
        return _R.INTEGRATION_INACTIVE
    return None


def is_usable(register: CashRegister) -> bool:
    """``is_usable`` of the API: usable over its own integration (design.md §6.5)."""
    return not_usable_reason(register, register.integration_id) is None


def get_usable_cash_register(
    ctx: TenantContext, cash_register_id: uuid.UUID, integration_id: uuid.UUID
) -> CashRegister:
    register = get_cash_register(ctx, cash_register_id)
    reason = not_usable_reason(register, integration_id)
    if reason is not None:
        raise CashRegisterNotUsable(reason)
    return register
