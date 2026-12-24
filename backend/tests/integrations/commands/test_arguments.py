"""``positive_int``, the ``--batch-size`` type of the operator commands of ``integrations``.

Shared by ``integrations_migrate_field_data`` (RF-INT-16) and ``integrations_reencrypt_credentials``
(ADR-0003 §5.4). A pure function: no database. argparse turns ``ArgumentTypeError`` into its own
usage error (exit 2); the commands' tests cover that path.
"""

from __future__ import annotations

from argparse import ArgumentTypeError

import pytest

from apps.integrations.management.arguments import positive_int


@pytest.mark.parametrize(("value", "expected"), [("1", 1), ("2", 2), ("500", 500), (" 7 ", 7)])
def test_RF_INT_16_positive_int_accepts_one_or_more(value: str, expected: int) -> None:
    assert positive_int(value) == expected


@pytest.mark.parametrize("value", ["0", "-1", "-500", "abc", "", "1.5", "1e3"])
def test_RF_INT_16_positive_int_refuses_anything_else(value: str) -> None:
    with pytest.raises(ArgumentTypeError) as refused:
        positive_int(value)

    assert str(refused.value) == "must be a positive integer"
    # No chained traceback: the ``int()`` failure is not shown behind argparse's message.
    assert refused.value.__cause__ is None
    assert refused.value.__suppress_context__ or refused.value.__context__ is None
