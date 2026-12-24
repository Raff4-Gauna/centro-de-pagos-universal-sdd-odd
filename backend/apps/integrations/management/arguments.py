"""Argument types shared by the operator commands of ``integrations``.

Outside ``commands/`` so that Django does not list it as a command.
"""

from __future__ import annotations

from argparse import ArgumentTypeError


def positive_int(value: str) -> int:
    """``--batch-size``: an integer of 1 or more, else argparse's own error (exit 2)."""
    try:
        number = int(value)
    except ValueError:
        raise ArgumentTypeError("must be a positive integer") from None
    if number < 1:
        raise ArgumentTypeError("must be a positive integer")
    return number
