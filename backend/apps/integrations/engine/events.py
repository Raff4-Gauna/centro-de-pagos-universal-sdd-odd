"""Whose account a webhook notice belongs to (SPEC-03 design §4.5; RN-ENG-17, Q-323).

Pure support for SPEC-07: it says how the notice and the integration accounts compare. Discarding
or alerting is SPEC-07's, which has the AC for it.
"""

from __future__ import annotations

from enum import StrEnum


class EventAccountCheck(StrEnum):
    """How the account of a notice compares with the account of its integration."""

    MATCH = "match"  # process
    NOT_IN_EVENT = "not_in_event"  # process: the notice doesn't say its account
    MISMATCH = "mismatch"  # discard without looking anything up, and alert
    INTEGRATION_ACCOUNT_UNKNOWN = "integration_account_unknown"  # process and alert (Q-323)


def check_event_account(
    event_account_id: str | None, integration_account_id: str | None
) -> EventAccountCheck:
    """``ProviderEvent.account_id`` against ``IntegrationContext.account_id``.

    Both are already validated by their DTOs; they're compared exactly, as the provider writes them.
    """
    if event_account_id is None:
        return EventAccountCheck.NOT_IN_EVENT
    if integration_account_id is None:
        return EventAccountCheck.INTEGRATION_ACCOUNT_UNKNOWN
    if event_account_id == integration_account_id:
        return EventAccountCheck.MATCH
    return EventAccountCheck.MISMATCH
