"""The one way the other modules reach a provider (design.md §3.7 ``provider_session``, §4.7).

``provider_session(ctx, integration_id, *, operation, new_charge=None)`` is a context manager that
hands out the adapter of the integration, built with its context (SPEC-05/06/07). In this order:

1. It refuses to open inside a transaction (``TransactionManagementError``, design.md §3.3): a
   provider call never holds a lock nor a connection in a transaction.
2. One read of the integration and its credential set, with its id and version, still sealed
   (another organization's is ``404``).
3. An operation of ``NEW_CHARGE_OPERATIONS`` requires the ``NewChargeLock`` its charge was admitted
   with (``selectors/locks.py``) and checks it on that same read: ``IntegrationNotUsable(reason)``,
   with nothing decrypted and no call to the provider, if the set is another one or the integration
   is no longer usable (RN-INT-26, Q-430 a), Q-440 a)). The set is the lock's only with the same id
   and version: a reactivation stores another one at version 1 again (Q-439 a)). It goes first:
   ``credentials_changed`` wins, the one reason SPEC-06 retries by taking the lock again, which
   gives the definitive one (design.md §11.3). The other operations are on existing charges: they
   take no lock and never ask whether the integration is usable (RN-INT-15).
4. What was read is decrypted (§4.8; a disconnected one is ``IntegrationWithoutCredentials``). A
   replacement that lands from here on does not change the set this session uses.
5. The adapter of its ``provider_code`` is built with that context.
6. ``yield``. A ``ProviderAuthError`` from the block goes to ``report_provider_auth_error`` with
   the id and version of step 2 and comes back as it was: no retry, no renewal (RN-INT-21, Q-409).
   Any other outcome, a success included, does not touch the connection status.

A call without its lock, with the one of another integration or with one it does not take is a
bug of the caller, not a state of the integration: ``TypeError`` or ``ValueError``, and no call.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from django.db import connection
from django.db.transaction import TransactionManagementError

from apps.common.tenancy.context import TenantContext
from apps.integrations.engine import (
    PAYMENT_CAPABILITIES,
    BaseAdapter,
    Operation,
    ProviderAuthError,
    get_registry,
)
from apps.integrations.selectors.credentials import StoredCredentials
from apps.integrations.selectors.locks import NewChargeLock
from apps.integrations.selectors.usability import (
    IntegrationNotUsable,
    IntegrationNotUsableReason,
    integration_not_usable_reason,
)
from apps.integrations.services.auth_failure import report_provider_auth_error
from apps.integrations.services.resolve_context import open_stored, read_stored

# The operations that create a new charge at the provider (design.md §3.7).
NEW_CHARGE_OPERATIONS: frozenset[Operation] = frozenset({Operation.CREATE_CHARGE})


def _refuse_inside_transaction() -> None:
    # As ``writes.run_connection_test``: the blocks a ``TestCase`` opens around each test are
    # marked ``_from_testcase`` (Django's ``atomic(durable=True)`` skips them the same way). Any
    # other open block refuses; in production none is marked, so this is ``in_atomic_block``.
    if any(not getattr(block, "_from_testcase", False) for block in connection.atomic_blocks):
        raise TransactionManagementError("a provider session never runs inside a transaction")


def _check_new_charge(
    stored: StoredCredentials, operation: Operation, new_charge: NewChargeLock | None
) -> None:
    """Step 3, on what step 2 read."""
    if operation not in NEW_CHARGE_OPERATIONS:
        if new_charge is not None:
            raise TypeError(f"{operation.value} does not create a charge: it takes no new_charge")
        return
    if not isinstance(new_charge, NewChargeLock):
        raise TypeError(f"{operation.value} creates a charge: new_charge must be its NewChargeLock")
    if new_charge.integration_id != stored.integration.pk:
        raise ValueError("new_charge is the lock of another integration")
    current = (stored.credential_set_id, stored.version)
    admitted = (new_charge.credential_set_id, new_charge.credential_version)
    if stored.sealed is not None and current != admitted:
        raise IntegrationNotUsable(IntegrationNotUsableReason.CREDENTIALS_CHANGED)
    # As the lock: which capability the charge needs was asked to ``get_usable_integration``.
    reason = integration_not_usable_reason(stored.integration, PAYMENT_CAPABILITIES)
    if reason is None and stored.sealed is None:
        # Only a disconnected integration has no set (RN-INT-24): without one there is no charge.
        reason = IntegrationNotUsableReason.INACTIVE
    if reason is not None:
        raise IntegrationNotUsable(reason)


@contextmanager
def provider_session(
    ctx: TenantContext,
    integration_id: uuid.UUID,
    *,
    operation: Operation,
    new_charge: NewChargeLock | None = None,
) -> Iterator[BaseAdapter]:
    operation = Operation(operation)
    _refuse_inside_transaction()
    started = time.perf_counter()
    stored = read_stored(ctx, integration_id, operation=operation.value, started=started)
    _check_new_charge(stored, operation, new_charge)
    context = open_stored(ctx, stored, operation=operation.value, started=started)
    adapter = get_registry().get(stored.integration.provider_code)(context)
    try:
        yield adapter
    except ProviderAuthError as error:
        report_provider_auth_error(
            ctx,
            integration_id,
            credential_set_id=stored.credential_set_id,
            version=stored.version,
            reason=error.reason,
            operation=operation,
        )
        raise
