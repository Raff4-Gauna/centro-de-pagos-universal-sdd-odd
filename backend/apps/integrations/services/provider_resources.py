"""What creating a link and creating a register share (design.md §4.6; T-INT-37, T-INT-39).

Both save a row that names a resource of the provider (a Store, a POS): made by it, imported from
its list or typed by hand. ``services/create_branch_link.py`` and
``services/create_cash_register.py`` keep their order and their rules; here are the steps that are
the same in both:

- ``creator_id``: only a user creates, and not in a suspended organization (RN-INT-15).
- ``clean_mode`` and ``clean_ref``: the two fields of the body that say where the reference comes
  from. An error names the field, never the value.
- ``is_admitted``: with ``POS_MANAGEMENT`` the resource is created or imported, without it the
  reference comes by hand (RN-INT-12, RN-INT-23, Q-438 a)).
- ``require_active``: the integration, then the ``Branch`` (Q-431 b)).
- ``provider_refusals``: the engine's errors as API errors, around ``provider_session``; stored
  data that can't be carried is ``409 field_data_outdated`` (design.md §12.4, Q-457 a)).
- ``require_listed``: an imported reference is one the provider lists (Q-428).
- ``save_new``: the ``INSERT`` in a savepoint; the uniqueness constraint that refused it, if any.
- ``log_not_saved``: the provider made the resource and the row was not saved (design.md §11.1).
"""

from __future__ import annotations

import uuid
from collections.abc import Collection, Iterator
from contextlib import contextmanager, suppress
from enum import StrEnum

from django.db import IntegrityError, transaction
from django.db.models import Model
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError

from apps.common.logging import get_logger
from apps.common.tenancy.context import OrgStatus, TenantContext, UserActor
from apps.common.tenancy.errors import OrganizationSuspended
from apps.integrations.domain.errors import ResourceInactiveReason
from apps.integrations.domain.field_validation import FIELD_MESSAGES, FieldErrorCode
from apps.integrations.domain.lifecycle import IntegrationStatus
from apps.integrations.engine import (
    BaseAdapter,
    Capability,
    ContractValueError,
    IntegrationError,
    ProviderRef,
)
from apps.integrations.errors import (
    CapabilityMissing,
    ResourceInactive,
    field_data_refused,
    provider_refused,
)
from apps.integrations.models import Integration
from apps.integrations.services.resolve_context import IntegrationWithoutCredentials
from apps.integrations.services.writes import Errors, refused_constraint
from apps.tenancy.models import Branch

NOT_AVAILABLE = "not_available"
_BY_PROVIDER = "Con este proveedor la referencia se crea o se importa."

logger = get_logger(__name__)


def creator_id(ctx: TenantContext) -> uuid.UUID:
    if not isinstance(ctx.actor, UserActor):
        raise TypeError("a link or a register is created by a user (created_by)")
    # Before any call to the provider (RN-INT-15); ``ensure_writable`` stays the authority.
    if ctx.organization_status is OrgStatus.SUSPENDED:
        raise OrganizationSuspended
    return ctx.actor.user_id


def fail(errors: Errors, field: str, code: FieldErrorCode) -> None:
    errors[field] = [ErrorDetail(FIELD_MESSAGES[code], code=code.value)]


def clean_mode[Mode: StrEnum](
    modes: type[Mode], value: object, field: str, errors: Errors
) -> Mode | None:
    known = {member.value: member for member in modes}
    mode = known.get(value) if isinstance(value, str) else None
    if mode is None:
        missing = value is None or value == ""
        fail(errors, field, FieldErrorCode.REQUIRED if missing else FieldErrorCode.INVALID)
    return mode


def clean_ref(value: object, field: str, errors: Errors, *, wanted: bool) -> str:
    """The reference a mode asks the user for, as the engine accepts one; empty if it does not."""
    missing = value is None or value == ""
    if not wanted:
        if not missing:
            fail(errors, field, FieldErrorCode.UNKNOWN_FIELD)
        return ""
    if missing:
        fail(errors, field, FieldErrorCode.REQUIRED)
        return ""
    if isinstance(value, str):
        with suppress(ContractValueError):
            return ProviderRef(value).value
    fail(errors, field, FieldErrorCode.INVALID)
    return ""


def is_admitted(
    adapter_cls: type[BaseAdapter], field: str, errors: Errors, *, by_hand: bool
) -> bool:
    """Whether the adapter takes the mode; what it cannot do at all is ``409`` right away."""
    manages = Capability.POS_MANAGEMENT in adapter_cls.capabilities
    if not by_hand and not manages:
        raise CapabilityMissing()
    if by_hand and manages:
        errors[field] = [ErrorDetail(_BY_PROVIDER, code=NOT_AVAILABLE)]
        return False
    return True


def require_active(integration: Integration, branch: Branch) -> None:
    if integration.status != IntegrationStatus.ACTIVE.value:
        raise ResourceInactive(ResourceInactiveReason.INTEGRATION_INACTIVE)
    if not branch.is_active:
        raise ResourceInactive(ResourceInactiveReason.BRANCH_INACTIVE)


@contextmanager
def provider_refusals() -> Iterator[None]:
    """Around ``provider_session``, so it has already seen the error (RN-INT-21)."""
    try:
        with field_data_refused():
            yield
    except IntegrationWithoutCredentials:
        # Disconnected since the check: an active integration always has its set (spec §10).
        raise ResourceInactive(ResourceInactiveReason.INTEGRATION_INACTIVE) from None
    except IntegrationError as error:
        raise provider_refused(error) from error


def require_listed(ref: str, listed: Collection[str], field: str) -> None:
    if ref not in listed:
        errors: Errors = {}
        fail(errors, field, FieldErrorCode.INVALID)
        raise ValidationError(errors)


def save_new(row: Model, constraints: Collection[str]) -> str | None:
    """The name of the one of ``constraints`` that refused ``row``; ``None`` once it is saved."""
    try:
        with transaction.atomic():
            row.save(force_insert=True)
    except IntegrityError as error:
        refused = refused_constraint(error)
        if refused not in constraints:
            raise  # any other integrity error is a bug
        return refused
    return None


def log_not_saved(
    event: str, *, integration: Integration, branch_id: uuid.UUID, error: Exception
) -> None:
    logger.warning(
        event,
        integration_id=str(integration.pk),
        branch_id=str(branch_id),
        provider_code=integration.provider_code,
        reason=error.default_code if isinstance(error, APIException) else "error",
    )
