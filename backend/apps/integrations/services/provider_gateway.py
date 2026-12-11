"""The one way the other modules reach a provider (design.md §3.7 ``provider_session``, §4.7).

``provider_session(ctx, integration_id, *, operation)`` is a context manager that hands out the
adapter of the integration, built with its context (SPEC-05/06/07). In this order:

1. It refuses to open inside a transaction (``TransactionManagementError``, design.md §3.3): a
   provider call never holds a lock nor a connection in a transaction.
2. It reads the version of the integration's credential set, still sealed (and its provider).
3. (T-INT-36: an operation that creates a new charge checks its ``NewChargeLock`` here.)
4. ``resolve_integration_context`` decrypts it (§4.8; another organization's is ``404``, a
   disconnected one ``IntegrationWithoutCredentials``).
5. The adapter of its ``provider_code`` is built with that context.
6. ``yield``. A ``ProviderAuthError`` from the block goes to ``report_provider_auth_error`` with
   the version of step 2 and comes back as it was: no retry, no renewal (RN-INT-21, Q-409). Any
   other outcome, a success included, does not touch the connection status.

Step 2 is its own read: ``resolve_integration_context`` (T-INT-26) does not return the version.
It runs **before** the decryption, so the version can only be older than the set decrypted, never
newer: if a replacement lands in between, the report finds another version and does not apply,
and a newer set is never marked invalid for an error of an older one.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from django.db import connection
from django.db.transaction import TransactionManagementError

from apps.common.tenancy.context import TenantContext
from apps.integrations.engine import BaseAdapter, Operation, ProviderAuthError, get_registry
from apps.integrations.models import CredentialSet
from apps.integrations.selectors.integrations import get_integration
from apps.integrations.services.auth_failure import report_provider_auth_error
from apps.integrations.services.resolve_context import resolve_integration_context


def _refuse_inside_transaction() -> None:
    # As ``writes.run_connection_test``: the blocks a ``TestCase`` opens around each test are
    # marked ``_from_testcase`` (Django's ``atomic(durable=True)`` skips them the same way). Any
    # other open block refuses; in production none is marked, so this is ``in_atomic_block``.
    if any(not getattr(block, "_from_testcase", False) for block in connection.atomic_blocks):
        raise TransactionManagementError("a provider session never runs inside a transaction")


@contextmanager
def provider_session(
    ctx: TenantContext, integration_id: uuid.UUID, *, operation: Operation
) -> Iterator[BaseAdapter]:
    operation = Operation(operation)
    _refuse_inside_transaction()
    read = (
        CredentialSet.objects.for_tenant(ctx)
        .filter(integration_id=integration_id)
        .values_list("version", "integration__provider_code")
        .first()
    )
    context = resolve_integration_context(ctx, integration_id, operation=operation.value)
    if read is None:
        # A set saved between both reads: its version is unknown, so a report never applies.
        version, provider_code = None, get_integration(ctx, integration_id).provider_code
    else:
        version, provider_code = read
    adapter = get_registry().get(provider_code)(context)
    try:
        yield adapter
    except ProviderAuthError as error:
        report_provider_auth_error(
            ctx, integration_id, version=version, reason=error.reason, operation=operation
        )
        raise
