"""Create an integration with a tested credential set (RF-INT-02, design.md §4.1).

``create_integration(ctx, *, provider_code, name, environment, credentials, configuration)``. Who
may call it (owner or admin, ``integration.create``) is the route's ``ActionPermission``
(T-INT-25); the organization is always ``ctx``'s (RN-INT-09) and ``created_by`` its user.

0. A suspended organization is refused at once, as ``ensure_writable`` would (RN-INT-15).
1. The body, without calling anybody: the provider enabled (registered and its flag on,
   ``provider_code``: ``not_available``, RN-INT-02), the name (trimmed, ``required``/``blank``/
   ``max_length``), the environment of the catalog that the adapter declares (RN-INT-03), the 16 KiB
   of the body and each section against the adapter's schema (``services/writes.py``, RN-INT-07).
   Every error comes in one ``400 validation_error`` that names fields, never values.
2. The name free among the active integrations of the organization (a ``for_tenant`` read; ``409
   conflict``, Q-426), before calling the provider.
3. ``test_connection`` of a candidate built in memory, outside any transaction, and
   ``decide_save`` (RN-INT-22): a ``Reject`` saves nothing (``400 connection_test_failed``).
4. One transaction: ``ensure_writable`` (the authority on the status), the integration in a
   savepoint, its sealed set and ``integration.created``. The constraints decide a race:
   ``integration_unique_active_name`` is ``409 conflict`` and ``integration_account_reserved`` is
   ``409 account_already_connected``, with a constant body (RN-INT-19); both are raised after
   the transaction, nothing saved.

The integration id is chosen before the test, so the context the adapter saw, the additional data
of the seal and the stored row name the same integration. ``configuration`` is stored as JSON: a
``decimal`` value as its text, never a ``float`` (C-02).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from django.db import IntegrityError, transaction
from django.db.models import Value
from django.db.models.functions import Lower
from django.utils import timezone
from rest_framework.exceptions import ErrorDetail, ValidationError

from apps.common.tenancy.context import OrgStatus, TenantContext, UserActor
from apps.common.tenancy.errors import OrganizationSuspended
from apps.common.tenancy.locks import ensure_writable
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.connection import Outcome, Reject, decide_save
from apps.integrations.domain.field_validation import CleanValue, is_storable
from apps.integrations.domain.lifecycle import IntegrationStatus
from apps.integrations.domain.names import normalize_name
from apps.integrations.engine import (
    BaseAdapter,
    Credentials,
    FieldSection,
    IntegrationContext,
    ProviderEnvironment,
)
from apps.integrations.errors import AccountAlreadyConnected, IntegrationNameConflict, save_rejected
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.models.integration import NAME_MAX_LENGTH
from apps.integrations.selectors.catalog import enabled_provider
from apps.integrations.services import writes
from apps.integrations.services.audit import audit_trigger, record_event

OPERATION = "create"
UNIQUE_ACTIVE_NAME = "integration_unique_active_name"
ACCOUNT_RESERVED = "integration_account_reserved"
_MESSAGES = {
    "required": "Este campo es obligatorio.",
    "invalid": "El valor de este campo no es válido.",
    "blank": "El nombre es obligatorio.",
    "max_length": f"Como máximo {NAME_MAX_LENGTH} caracteres.",
    "not_available": "Ese proveedor no está disponible.",
}


@dataclass(frozen=True, slots=True)
class CreatedIntegration:
    """The stored integration and what its test answered (the ``201`` shows both, T-INT-25)."""

    integration: Integration
    outcome: Outcome


@dataclass(frozen=True, slots=True)
class _Body:
    adapter_cls: type[BaseAdapter]
    name: str
    environment: ProviderEnvironment
    credentials: dict[str, CleanValue] = field(repr=False)
    configuration: dict[str, CleanValue] = field(repr=False)


@audit_trigger(IntegrationsAuditAction.INTEGRATION_CREATED)
def create_integration(
    ctx: TenantContext,
    *,
    provider_code: object,
    name: object,
    environment: object,
    credentials: object,
    configuration: object = None,
) -> CreatedIntegration:
    actor = ctx.actor
    if not isinstance(actor, UserActor):
        raise TypeError("an integration is created by a user (created_by)")
    # Before any call to the provider, as ensure_writable decides for a user (RN-INT-15); the
    # lock inside the transaction stays the authority (the status may change meanwhile).
    if ctx.organization_status is OrgStatus.SUSPENDED:
        raise OrganizationSuspended
    sections = (credentials, {} if configuration is None else configuration)
    body = _clean(provider_code, name, environment, *sections)
    if not name_is_free(ctx, body.name):
        raise IntegrationNameConflict()

    integration_id = uuid.uuid4()
    candidate = IntegrationContext(
        integration_id=integration_id,
        organization_id=ctx.organization_id,
        environment=body.environment,
        account_id=None,
        credentials=Credentials({key: str(value) for key, value in body.credentials.items()}),
        configuration=body.configuration,
    )
    outcome = writes.run_connection_test(
        body.adapter_cls, candidate, operation=OPERATION, integration_id=None
    )
    decision = decide_save(outcome, known_account=None)
    if isinstance(decision, Reject):
        raise save_rejected(decision.code, decision.reason)

    now = timezone.now()
    integration = Integration(
        id=integration_id,
        organization_id=ctx.organization_id,
        provider_code=body.adapter_cls.provider_code,
        name=body.name,
        environment=body.environment.value,
        configuration=writes.storable(body.configuration),
        field_schema_version=body.adapter_cls.field_schema.version,
        created_by_id=actor.user_id,
    )
    writes.apply_save(integration, decision, now=now)
    with transaction.atomic():
        ensure_writable(ctx)
        refused = _insert_integration(integration)
        if refused is None:
            schema = body.adapter_cls.field_schema
            columns = writes.sealed_set_fields(
                ctx.organization_id,
                integration_id,
                schema.credentials,
                body.credentials,
                schema_version=schema.version,
                now=now,
            )
            CredentialSet.objects.for_tenant(ctx).create(
                integration=integration, version=1, updated_by_id=actor.user_id, **columns
            )
            record_event(
                IntegrationsAuditAction.INTEGRATION_CREATED,
                ctx=ctx,
                metadata=_created_metadata(integration, body),
            )
            return CreatedIntegration(integration=integration, outcome=outcome)
    # Raised outside the except block and the transaction: the database message is not chained.
    if refused == ACCOUNT_RESERVED:
        raise AccountAlreadyConnected()
    raise IntegrationNameConflict()


def name_is_free(ctx: TenantContext, name: str) -> bool:
    """No active integration of the organization has ``name`` (as the constraint compares)."""
    active = Integration.objects.for_tenant(ctx).filter(status=IntegrationStatus.ACTIVE.value)
    taken = active.annotate(name_key=Lower("name")).filter(name_key=Lower(Value(name)))
    return not taken.exists()


def _insert_integration(integration: Integration) -> str | None:
    """Inserts in a savepoint; the name of a known constraint that refused it, else ``None``."""
    try:
        with transaction.atomic():
            integration.save(force_insert=True)
    except IntegrityError as error:
        refused = writes.refused_constraint(error)
        if refused not in (UNIQUE_ACTIVE_NAME, ACCOUNT_RESERVED):
            raise  # any other integrity error is a bug
        return refused
    return None


def _clean(
    provider_code: object,
    name: object,
    environment: object,
    credentials: object,
    configuration: object,
) -> _Body:
    errors: dict[str, list[ErrorDetail]] = {}
    adapter_cls = _provider(provider_code, errors)
    clean_name = _name(name, errors)
    clean_environment = _environment(environment, adapter_cls, errors)
    too_large = writes.body_too_large(credentials, configuration)
    if too_large:
        raise ValidationError({**errors, **too_large})
    values: dict[FieldSection, dict[str, CleanValue]] = {}
    if adapter_cls is not None:
        for section, raw in (
            (FieldSection.CREDENTIALS, credentials),
            (FieldSection.CONFIGURATION, configuration),
        ):
            values[section], section_errors = writes.check_section(
                adapter_cls, section, raw, environment=clean_environment
            )
            errors.update(section_errors)
    if errors or adapter_cls is None or clean_environment is None:
        raise ValidationError(errors)
    return _Body(
        adapter_cls=adapter_cls,
        name=clean_name,
        environment=clean_environment,
        credentials=values[FieldSection.CREDENTIALS],
        configuration=values[FieldSection.CONFIGURATION],
    )


def _fail(errors: dict[str, list[ErrorDetail]], field: str, code: str) -> None:
    errors[field] = [ErrorDetail(_MESSAGES[code], code=code)]


def _provider(code: object, errors: dict[str, list[ErrorDetail]]) -> type[BaseAdapter] | None:
    if code is None or code == "":
        _fail(errors, "provider_code", "required")
        return None
    adapter_cls = enabled_provider(code) if isinstance(code, str) else None
    if adapter_cls is None:
        _fail(errors, "provider_code", "not_available")
    return adapter_cls


def _name(name: object, errors: dict[str, list[ErrorDetail]]) -> str:
    if name is None:
        _fail(errors, "name", "required")
        return ""
    if not isinstance(name, str) or not is_storable(name):
        _fail(errors, "name", "invalid")
        return ""
    clean = normalize_name(name)
    if not clean:
        _fail(errors, "name", "blank")
    elif len(clean) > NAME_MAX_LENGTH:
        _fail(errors, "name", "max_length")
    return clean


def _environment(
    value: object,
    adapter_cls: type[BaseAdapter] | None,
    errors: dict[str, list[ErrorDetail]],
) -> ProviderEnvironment | None:
    """A value of the catalog (RN-INT-03) that the adapter declares; ``None`` if it is not one."""
    if value is None or value == "":
        _fail(errors, "environment", "required")
        return None
    known = {member.value: member for member in ProviderEnvironment}
    environment = known.get(value) if isinstance(value, str) else None
    if environment is None or (adapter_cls and environment not in adapter_cls.environments):
        _fail(errors, "environment", "invalid")
        return None
    return environment


def _created_metadata(integration: Integration, body: _Body) -> dict[str, object]:
    """Names and ids only: never a value of the set nor of the configuration (RN-INT-04)."""
    return {
        "integration_id": str(integration.pk),
        "provider_code": integration.provider_code,
        "environment": integration.environment,
        "connection_status": integration.connection_status,
        "loaded_fields": sorted({*body.credentials, *body.configuration}),
    }
