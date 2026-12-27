"""Edit an integration's name and configuration (RF-INT-04, design.md §6.1).

``update_integration(ctx, integration_id, changes)``. Who may call it (owner or admin,
``integration.update``, ``WRITE``) is the route's ``ActionPermission`` (AC-INT-11); the
organization is always ``ctx``'s (RN-INT-09).

- The body is ``{name?, configuration?}`` and strict: ``environment`` is ``read_only`` (it never
  changes; another environment is another integration, Q-414 a)) and any other key
  (``credentials``, ``organization_id``, ``status``…) is ``unknown_field``. Credentials are only
  replaced through their own route (RN-INT-06). The name is stored without spaces at both ends
  (``domain/names.py``), not empty and up to ``NAME_MAX_LENGTH``. Every error is one ``400
  validation_error`` that names fields, never values, and nothing is written.
- One transaction (design.md §3.3): ``ensure_writable`` (``organization_suspended``, RN-INT-15),
  the integration locked (``selectors/integrations.py::lock_integration``; another
  organization's is the ``404`` of one that does not exist, RN-INT-09), then ``configuration``:
  the whole section, replacing the stored one, checked against the schema of the integration's
  adapter field by field and then by its ``validate_fields`` with the stored environment
  (``services/writes.py::check_section``, RN-INT-07). The adapter class only matters when
  ``configuration`` comes: an integration whose provider left the registry can still be renamed,
  and editing its configuration is ``409 provider_not_registered`` inside the transaction, so
  nothing is written (``selectors/catalog.py::registered_adapter``, Q-422 a)).
- Editing never calls ``test_connection`` and never touches the connection state (AC-INT-31,
  RN-INT-22): no credential changes here.
- A field whose value is already the stored one is not a change; an edit that changes nothing
  writes nothing and emits nothing. ``integration.updated`` names the changed fields, never their
  values (design.md §6.4).
- The name is unique, without case, among the active integrations of the organization
  (``integration_unique_active_name``, Q-426). The database decides it, in a savepoint: a taken
  name is ``409 conflict`` (design.md §6.1), raised outside the ``except`` block so the database
  message (which names the values) is not chained. Any other integrity error is a bug.

``configuration`` is stored as JSON: a ``decimal`` value as its text, never a ``float`` (C-02).
A changed ``configuration`` is stored with the adapter's current ``field_schema_version`` in the
same ``UPDATE`` (RN-INT-28, design.md §12.3); the version is not one of the ``changed_fields``.
"Changed" is against the stored configuration carried to the current version (``current_section``,
which leaves out an empty optional as the body's check does): a body equal to what the detail shows
writes nothing and emits nothing (AC-INT-48). When the stored one can't be carried, the failure is
logged (``integrations.field_data_outdated``, ``operation=edit``) and the body is compared against
what is stored; a different, valid body replaces the section and recovers it (AC-INT-49).
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any

from django.db import IntegrityError, transaction
from rest_framework.exceptions import ErrorDetail, ValidationError

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import ensure_writable
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.field_data import FieldDataOutdated
from apps.integrations.domain.field_validation import is_storable
from apps.integrations.domain.names import normalize_name
from apps.integrations.engine import FieldSection, ProviderEnvironment
from apps.integrations.errors import IntegrationNameConflict
from apps.integrations.models import Integration
from apps.integrations.models.integration import NAME_MAX_LENGTH
from apps.integrations.selectors.catalog import registered_adapter
from apps.integrations.selectors.integrations import lock_integration
from apps.integrations.services import writes
from apps.integrations.services.audit import audit_trigger, record_event
from apps.integrations.services.create_integration import UNIQUE_ACTIVE_NAME
from apps.integrations.services.resolve_context import EDIT, current_or_log
from apps.tenancy.services.fields import unknown_field_errors

UPDATE_FIELDS = ("name", "configuration")
READ_ONLY_FIELDS = ("environment",)
READ_ONLY = "read_only"
_MESSAGES = {
    READ_ONLY: "Este campo no se puede cambiar.",
    "invalid": "Tiene que ser un texto.",
    "blank": "El nombre es obligatorio.",
    "max_length": f"Como máximo {NAME_MAX_LENGTH} caracteres.",
}


def _error(code: str) -> list[ErrorDetail]:
    return [ErrorDetail(_MESSAGES[code], code=code)]


def clean_name(changes: Mapping[str, object]) -> dict[str, str]:
    """The keys of the body and the name; ``ValidationError`` with every wrong field."""
    errors = unknown_field_errors(changes, (*UPDATE_FIELDS, *READ_ONLY_FIELDS))
    errors.update({field: _error(READ_ONLY) for field in READ_ONLY_FIELDS if field in changes})
    cleaned: dict[str, str] = {}
    if "name" in changes:
        value = changes["name"]
        if not isinstance(value, str) or not is_storable(value):
            errors["name"] = _error("invalid")
        elif not (name := normalize_name(value)):
            errors["name"] = _error("blank")
        elif len(name) > NAME_MAX_LENGTH:
            errors["name"] = _error("max_length")
        else:
            cleaned["name"] = name
    if errors:
        raise ValidationError(errors)
    return cleaned


@audit_trigger(IntegrationsAuditAction.INTEGRATION_UPDATED)
def update_integration(
    ctx: TenantContext, integration_id: uuid.UUID, changes: Mapping[str, object]
) -> Integration:
    """Renames the integration and replaces its configuration; never its credentials."""
    cleaned: dict[str, Any] = dict(clean_name(changes))
    with transaction.atomic():
        ensure_writable(ctx)
        integration = lock_integration(ctx, integration_id)
        version: int | None = None
        # ``None`` for a stored section that can't be carried: any valid one counts as a change.
        current: dict[str, Any] = {"name": integration.name}
        if "configuration" in changes:
            cleaned["configuration"], version, current["configuration"] = _configuration(
                integration, changes["configuration"]
            )
        changed = [field for field, value in cleaned.items() if current[field] != value]
        if not changed:
            return integration
        for field in changed:
            setattr(integration, field, cleaned[field])
        saved = list(changed)
        if "configuration" in changed and version is not None:
            integration.field_schema_version = version
            saved.append("field_schema_version")
        if _save(integration, saved):
            record_event(
                IntegrationsAuditAction.INTEGRATION_UPDATED,
                ctx=ctx,
                metadata={"integration_id": str(integration.pk), "changed_fields": changed},
            )
            return integration
    raise IntegrationNameConflict()


def _configuration(
    integration: Integration, values: object
) -> tuple[dict[str, Any], int, Mapping[str, Any] | None]:
    """The checked section as stored, the schema version it was checked against and the stored one.

    ``validate_fields`` runs with the integration's environment. The stored one is in the current
    version, or ``None`` when it can't be carried: then any valid section is written, so a full
    edit recovers it even with the same values (AC-INT-49, design.md §12.3).
    """
    adapter_cls = registered_adapter(integration, operation=EDIT)
    environment = ProviderEnvironment(integration.environment)
    clean, errors = writes.check_section(
        adapter_cls, FieldSection.CONFIGURATION, values, environment=environment, name_unknown=True
    )
    if errors:
        raise ValidationError(errors)
    try:
        stored: Mapping[str, Any] | None = current_or_log(
            adapter_cls,
            FieldSection.CONFIGURATION,
            integration.configuration,
            stored_version=integration.field_schema_version,
            integration=integration,
            operation=EDIT,
        )
    except FieldDataOutdated:
        stored = None
    return writes.storable(clean), adapter_cls.field_schema.version, stored


def _save(integration: Integration, fields: list[str]) -> bool:
    """Saves ``fields`` in a savepoint; ``False`` if the name is taken among the active ones."""
    try:
        with transaction.atomic():
            integration.save(update_fields=[*fields, "updated_at"])
    except IntegrityError as error:
        if writes.refused_constraint(error) != UNIQUE_ACTIVE_NAME:
            raise  # any other integrity error is a bug
        return False
    return True
