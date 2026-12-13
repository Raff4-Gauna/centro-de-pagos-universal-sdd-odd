"""Resolve an integration's ``IntegrationContext`` for one operation (RF-INT-08, design.md §4.8).

``resolve_integration_context(ctx, integration_id, *, operation=None)``: what an adapter is built
with. The other modules reach it through ``provider_session`` (T-INT-27) and SPEC-07 calls it for
``verify_webhook`` (design.md §3.7). Steps:

1. The integration and its sealed set, ``for_tenant(ctx)`` (``selectors/credentials.py``): one of
   another organization is ``404 not_found`` and nothing is decrypted (AC-INT-16, RN-INT-05).
2. Neither the suspension of the organization nor the deactivation of the integration stops it
   (RN-INT-15, AC-INT-17, AC-INT-18): the system processes over existing charges keep resolving.
   Whether a *new* charge may use the integration is ``selectors/usability.py`` and
   ``provider_session``'s question, never this one. A disconnected integration has no set:
   ``IntegrationWithoutCredentials``.
3. The adapter class of its ``provider_code`` (``get_registry().get``; out of the registry,
   ``ProviderNotRegistered`` propagates, before anything is decrypted; Q-422).
4. ``open_sealed`` with the key of the row (ADR-0003 §3). Its key out of the keyring logs
   ``integrations.cipher_key_missing`` (``integration_id``, ``cipher_key_id``) and re-raises
   ``CredentialKeyUnavailable``: it is not the provider's fault, nothing becomes
   ``credentials_invalid`` (ADR-0003 §5). A blob copied from another row does not open (the
   additional data binds organization, integration and key): ``CredentialDecryptError``.
5. ``Credentials`` with the decrypted secret fields **and** the non-secret ones of
   ``public_fields`` (the whole ``credentials`` section, design.md §3.6), every value as text, as
   the create service builds its candidate; the ``account_id`` of the integration; its
   ``configuration`` with each ``decimal`` field of the adapter's schema read back as ``Decimal``
   (stored as its text, ``writes.storable``; never a ``float``, C-02).

Every outcome logs ``integrations.context_resolved`` (``integration_id``, ``provider_code``,
``operation``, ``result``, ``duration_ms``; design.md §3.10). No decrypted value, ciphertext nor
key reaches a log, an exception, a ``repr`` or an event (C-06, C-16): ``Credentials`` and the
context's ``repr`` are redacted by the engine. Nothing is written and no transaction is opened.

It is two functions in a row, for ``provider_session`` to check a new charge in between (design.md
§4.7 step 3): ``read_stored`` (step 1, still sealed) and ``open_stored`` (steps 2 to 5), which never
reads the database again: what it opens is what was checked.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Mapping
from decimal import Decimal
from enum import StrEnum
from typing import Any

from rest_framework.exceptions import NotFound
from structlog.stdlib import BoundLogger

from apps.common.logging import get_logger
from apps.common.tenancy.context import TenantContext
from apps.integrations.domain.credential_cipher import (
    CredentialDecryptError,
    CredentialKeyUnavailable,
    Sealed,
    open_sealed,
)
from apps.integrations.domain.lifecycle import IntegrationStatus
from apps.integrations.engine import (
    BaseAdapter,
    Credentials,
    FieldType,
    IntegrationContext,
    ProviderEnvironment,
    ProviderNotRegistered,
    get_registry,
)
from apps.integrations.keyring import get_keyring
from apps.integrations.selectors.credentials import StoredCredentials, stored_credentials

CONTEXT_RESOLVED_EVENT = "integrations.context_resolved"
CIPHER_KEY_MISSING_EVENT = "integrations.cipher_key_missing"

logger = get_logger(__name__)


class ResolveResult(StrEnum):
    """``result`` of ``integrations.context_resolved``."""

    RESOLVED = "resolved"
    NOT_FOUND = "not_found"
    WITHOUT_CREDENTIALS = "without_credentials"
    PROVIDER_NOT_REGISTERED = "provider_not_registered"
    CIPHER_KEY_MISSING = "cipher_key_missing"
    DECRYPT_FAILED = "decrypt_failed"


_R = ResolveResult


class IntegrationWithoutCredentials(Exception):  # noqa: N818 - the name design.md §4.8 publishes
    """A disconnected integration: it has no credential set to resolve (RN-INT-24)."""

    def __init__(self) -> None:
        super().__init__("the integration has no credential set")


def resolve_integration_context(
    ctx: TenantContext, integration_id: uuid.UUID, *, operation: str | None = None
) -> IntegrationContext:
    started = time.perf_counter()
    stored = read_stored(ctx, integration_id, operation=operation, started=started)
    return open_stored(ctx, stored, operation=operation, started=started)


def read_stored(
    ctx: TenantContext, integration_id: uuid.UUID, *, operation: str | None, started: float
) -> StoredCredentials:
    """The integration and its set as one read gives them, still sealed."""
    try:
        return stored_credentials(ctx, integration_id)
    except NotFound:
        logger.info(
            CONTEXT_RESOLVED_EVENT,
            integration_id=str(integration_id),
            operation=operation,
            provider_code=None,
            **_outcome(_R.NOT_FOUND, started),
        )
        raise


def open_stored(
    ctx: TenantContext, stored: StoredCredentials, *, operation: str | None, started: float
) -> IntegrationContext:
    """The context of what ``read_stored`` read; ``started``, when the resolution did (the log)."""
    integration = stored.integration
    log = logger.bind(
        integration_id=str(integration.pk),
        operation=operation,
        provider_code=integration.provider_code,
    )
    sealed = stored.sealed
    if sealed is None or integration.status == IntegrationStatus.DISCONNECTED.value:
        log.info(CONTEXT_RESOLVED_EVENT, **_outcome(_R.WITHOUT_CREDENTIALS, started))
        raise IntegrationWithoutCredentials()
    try:
        adapter_cls = get_registry().get(integration.provider_code)
    except ProviderNotRegistered:
        log.warning(CONTEXT_RESOLVED_EVENT, **_outcome(_R.PROVIDER_NOT_REGISTERED, started))
        raise
    secrets = _open(ctx, integration.pk, sealed, log, started)
    context = IntegrationContext(
        integration_id=integration.pk,
        organization_id=integration.organization_id,
        environment=ProviderEnvironment(integration.environment),
        account_id=integration.account_id,
        credentials=Credentials(_credential_values(stored.public_fields, secrets)),
        configuration=_configuration(adapter_cls, integration.configuration),
    )
    log.info(CONTEXT_RESOLVED_EVENT, **_outcome(_R.RESOLVED, started))
    return context


def _open(
    ctx: TenantContext,
    integration_id: uuid.UUID,
    sealed: Sealed,
    log: BoundLogger,
    started: float,
) -> dict[str, str]:
    """The secret fields; each failure logged by its ids only and re-raised as it came."""
    try:
        return open_sealed(get_keyring(), ctx.organization_id, integration_id, sealed)
    except CredentialKeyUnavailable as error:
        logger.error(
            CIPHER_KEY_MISSING_EVENT,
            integration_id=str(integration_id),
            cipher_key_id=error.key_id,
        )
        log.error(CONTEXT_RESOLVED_EVENT, **_outcome(_R.CIPHER_KEY_MISSING, started))
        raise
    except CredentialDecryptError:
        log.error(CONTEXT_RESOLVED_EVENT, **_outcome(_R.DECRYPT_FAILED, started))
        raise


def _outcome(result: ResolveResult, started: float) -> dict[str, Any]:
    return {"result": result.value, "duration_ms": round((time.perf_counter() - started) * 1000)}


def _credential_values(public: Mapping[str, Any], secrets: Mapping[str, str]) -> dict[str, str]:
    """The whole ``credentials`` section, as text (the create service's conversion, T-INT-24)."""
    return {**{name: str(value) for name, value in public.items()}, **secrets}


def _configuration(adapter_cls: type[BaseAdapter], stored: Mapping[str, Any]) -> dict[str, Any]:
    """The stored configuration, each ``decimal`` field of the schema as ``Decimal`` (C-02)."""
    decimals = {
        spec.name
        for spec in adapter_cls.field_schema.configuration
        if spec.type is FieldType.DECIMAL
    }
    return {
        name: Decimal(value) if name in decimals and isinstance(value, str) else value
        for name, value in stored.items()
    }
