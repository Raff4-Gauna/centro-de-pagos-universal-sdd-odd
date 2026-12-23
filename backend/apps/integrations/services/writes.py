"""What create, replace and reactivate share when they write a credential set (design.md §3.2).

- ``check_section``: one section of a body, first field by field (``domain/field_validation.py``),
  then the adapter's ``validate_fields`` (of the class: no network, nothing decrypted), only on a
  section that passed the first check, so an adapter never sees a value of the wrong type
  (design.md §3.6). Errors are keyed ``<section>.<field>`` (``<section>`` for one about the whole
  section) and never carry a value (design.md §7). ``body_too_large`` is the 16 KiB of every
  section together. ``checked_credentials`` is both for a body that is only a new set (replace,
  reactivate): every error in one ``400 validation_error``; ``candidate_credentials`` is the set
  as the adapter receives it, every value as text (the create service's conversion).
- ``run_connection_test``: ``test_connection`` outside any transaction (design.md §3.3, §7), its
  result as an ``Outcome`` of ``domain/connection.py`` and one ``integrations.connection_test``
  log (design.md §3.10). The engine already turned auth and availability errors into a status;
  the other provider errors become ``Raised``, anything else is a bug and propagates.
- ``sealed_set_fields``: the columns of a ``CredentialSet``, the secret fields sealed with the
  active key (ADR-0003) and the non-secret ones in ``public_fields``, with the adapter's current
  ``field_schema_version`` (RN-INT-28, design.md §12.3). ``storable`` is what a JSON
  column keeps of checked values: a ``Decimal`` as its text, never a ``float`` (C-02). The engine
  only admits string and choice fields in ``credentials`` (Q-329), so there it is a net.
- ``apply_save``: the connection state a ``Save`` decided, on the integration in memory.
- ``refused_constraint``: the name of the constraint behind an ``IntegrityError``; the caller
  raises its own error outside the ``except`` block, so the database message (which names the
  conflicting values) is not chained to it.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, connection
from django.db.transaction import TransactionManagementError
from rest_framework.exceptions import ErrorDetail, ValidationError
from rest_framework.settings import api_settings

from apps.common.logging import get_logger
from apps.integrations.domain import connection as decisions
from apps.integrations.domain.credential_cipher import seal
from apps.integrations.domain.field_validation import (
    FIELD_MESSAGES,
    CleanValue,
    FieldErrorCode,
    sections_too_large,
    validate_section,
)
from apps.integrations.engine import (
    BaseAdapter,
    ConnectionResult,
    Credentials,
    FieldIssue,
    FieldSection,
    FieldSpec,
    IntegrationContext,
    ProviderEnvironment,
    ProviderNotFound,
    ProviderRejected,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.keyring import get_keyring
from apps.integrations.models import Integration

CONNECTION_TEST_EVENT = "integrations.connection_test"
Errors = dict[str, list[ErrorDetail]]

logger = get_logger(__name__)

_RAISED = (
    (ProviderValidationError, decisions.RaisedKind.VALIDATION),
    (ProviderRejected, decisions.RaisedKind.REJECTED),
    (ProviderNotFound, decisions.RaisedKind.NOT_FOUND),
    (ProviderUnknown, decisions.RaisedKind.UNKNOWN),
)


def _error(code: FieldErrorCode) -> list[ErrorDetail]:
    return [ErrorDetail(FIELD_MESSAGES[code], code=code.value)]


def body_too_large(*sections: object) -> Errors:
    """``too_large`` on the whole body when its sections add up to more than 16 KiB (§7)."""
    mappings = [section for section in sections if isinstance(section, Mapping)]
    if len(mappings) == len(sections) and sections_too_large(*mappings):
        return {api_settings.NON_FIELD_ERRORS_KEY: _error(FieldErrorCode.TOO_LARGE)}
    return {}


def check_section(
    adapter_cls: type[BaseAdapter],
    section: FieldSection,
    values: object,
    *,
    environment: ProviderEnvironment | None,
    name_unknown: bool = False,
) -> tuple[dict[str, CleanValue], Errors]:
    """The clean values and the errors; ``validate_fields`` only with a known ``environment``.

    The unknown fields are one ``unknown_field`` on the section: the name sent may be a misplaced
    secret (Q-443 a)). A route that takes no credentials passes ``name_unknown=True`` to name them;
    the ``credentials`` section never does.
    """
    specs: Sequence[FieldSpec] = getattr(adapter_cls.field_schema, section.value)
    checked = validate_section(specs, values)
    silent = section is FieldSection.CREDENTIALS or not name_unknown
    errors: Errors = {}
    for error in checked.errors:
        hidden = silent and error.code is FieldErrorCode.UNKNOWN_FIELD
        key = section.value if hidden or error.name is None else f"{section.value}.{error.name}"
        errors.setdefault(key, _error(error.code))
    clean = dict(checked.values)
    if errors or environment is None:
        return clean, errors
    issues = adapter_cls.validate_fields(section, clean, environment=environment)
    for issue in issues:
        if not isinstance(issue, FieldIssue) or issue.section is not section:
            raise TypeError("validate_fields must answer FieldIssues of the section it was given")
        errors.setdefault(f"{section.value}.{issue.name}", _error(FieldErrorCode.INVALID))
    return clean, errors


def checked_credentials(
    adapter_cls: type[BaseAdapter], values: object, *, environment: ProviderEnvironment
) -> dict[str, CleanValue]:
    """A new ``credentials`` section, checked whole before any call; ``ValidationError`` if not."""
    errors = body_too_large(values)
    if not errors:
        clean, errors = check_section(
            adapter_cls, FieldSection.CREDENTIALS, values, environment=environment
        )
    if errors:
        raise ValidationError(errors)
    return clean


def candidate_credentials(values: Mapping[str, CleanValue]) -> Credentials:
    """The set a connection test receives before it is stored: every value as text."""
    return Credentials({name: str(value) for name, value in values.items()})


def run_connection_test(
    adapter_cls: type[BaseAdapter],
    context: IntegrationContext,
    *,
    operation: str,
    integration_id: uuid.UUID | None,
) -> decisions.Outcome:
    """``test_connection`` of a candidate or a stored set; never inside a transaction."""
    # The blocks a ``TestCase`` opens around each test are marked ``_from_testcase``; Django's
    # ``atomic(durable=True)`` check skips them the same way. Any other open block refuses: in
    # production none is marked, so this is ``in_atomic_block`` and fails closed.
    if any(not getattr(block, "_from_testcase", False) for block in connection.atomic_blocks):
        raise TransactionManagementError("a connection test never runs inside a transaction")
    log = logger.bind(
        integration_id=None if integration_id is None else str(integration_id),
        provider_code=adapter_cls.provider_code,
        operation=operation,
    )
    started = time.perf_counter()
    try:
        outcome = _outcome(adapter_cls(context))
    except Exception:
        # Outside the taxonomy: a bug. Logged without its message, which may carry anything.
        log.warning(CONNECTION_TEST_EVENT, result="error", reason=None, duration_ms=_ms(started))
        raise
    result = {
        decisions.Connected: ConnectionResult.CONNECTED.value,
        decisions.AuthInvalid: ConnectionResult.AUTH_INVALID.value,
        decisions.Unreachable: ConnectionResult.UNREACHABLE.value,
    }.get(type(outcome), "error")
    log.info(
        CONNECTION_TEST_EVENT,
        result=result,
        reason=getattr(outcome, "reason", None),
        duration_ms=_ms(started),
    )
    return outcome


def _ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _outcome(adapter: BaseAdapter) -> decisions.Outcome:
    try:
        status = adapter.test_connection()
    except (ProviderValidationError, ProviderRejected, ProviderNotFound, ProviderUnknown) as error:
        kind = next(kind for raised, kind in _RAISED if isinstance(error, raised))
        return decisions.Raised(kind, error.reason.value)
    reason = None if status.reason is None else status.reason.value
    if status.result is ConnectionResult.CONNECTED:
        return decisions.Connected(str(status.account_id))
    if status.result is ConnectionResult.AUTH_INVALID:
        return decisions.AuthInvalid(str(reason))
    return decisions.Unreachable(str(reason))


def sealed_set_fields(
    organization_id: uuid.UUID,
    integration_id: uuid.UUID,
    specs: Sequence[FieldSpec],
    values: Mapping[str, CleanValue],
    *,
    schema_version: int,
    now: datetime,
) -> dict[str, Any]:
    """The columns of a ``CredentialSet`` for ``values`` (a checked ``credentials`` section).

    ``schema_version`` is the version of the schema ``values`` were checked against: the adapter's
    current one (RN-INT-28).
    """
    secret_names = {spec.name for spec in specs if spec.secret}
    secrets = {name: str(value) for name, value in values.items() if name in secret_names}
    public = storable({name: value for name, value in values.items() if name not in secret_names})
    sealed = seal(get_keyring(), organization_id, integration_id, secrets)
    return {
        "key_id": sealed.key_id,
        "format_version": sealed.format_version,
        "ciphertext": sealed.blob,
        "public_fields": public,
        "field_schema_version": schema_version,
        "secret_field_names": sorted(secrets),
        "credentials_updated_at": now,
    }


def storable(values: Mapping[str, CleanValue]) -> dict[str, Any]:
    """JSON values: a ``Decimal`` as its text, never a ``float`` (C-02)."""
    return {
        key: str(value) if isinstance(value, Decimal) else value for key, value in values.items()
    }


def apply_save(integration: Integration, decision: decisions.Save, *, now: datetime) -> None:
    """The state of a saved test (design.md §4.2); the account only when the decision gives one."""
    integration.connection_status = decision.connection_status.value
    integration.connection_reason = decision.reason
    integration.connection_checked_at = now
    if decision.account_id is not None:
        integration.account_id = decision.account_id
    integration.account_unconfirmed = decision.account_unconfirmed


def refused_constraint(error: IntegrityError) -> str | None:
    """The constraint PostgreSQL names for ``error``; ``None`` if it names none."""
    diagnostics = getattr(error.__cause__, "diag", None)
    name = getattr(diagnostics, "constraint_name", None)
    return name if isinstance(name, str) else None
