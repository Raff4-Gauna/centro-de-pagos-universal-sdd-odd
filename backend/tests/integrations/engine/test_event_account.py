"""``check_event_account``: support for RN-ENG-17 (design §4.5, Q-323).

These tests don't verify the rule: discarding and alerting are SPEC-07's, which has their AC.
"""

from __future__ import annotations

import pytest

from apps.integrations import engine
from apps.integrations.engine import EventAccountCheck

ACCOUNT, OTHER = "fake-acct-1", "fake-acct-2"


@pytest.mark.parametrize(
    ("event", "integration", "expected"),
    [
        (ACCOUNT, ACCOUNT, EventAccountCheck.MATCH),
        (None, ACCOUNT, EventAccountCheck.NOT_IN_EVENT),
        (None, None, EventAccountCheck.NOT_IN_EVENT),  # nothing to compare: not an alert
        (ACCOUNT, OTHER, EventAccountCheck.MISMATCH),
        (ACCOUNT, ACCOUNT.upper(), EventAccountCheck.MISMATCH),  # as the provider writes it
        (ACCOUNT, None, EventAccountCheck.INTEGRATION_ACCOUNT_UNKNOWN),
    ],
)
def test_RN_ENG_17_check_event_account_cases(
    event: str | None, integration: str | None, expected: EventAccountCheck
) -> None:
    assert engine.check_event_account(event, integration) is expected
