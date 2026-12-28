"""AC-PLT-35 (RN-PLT-15, Q-066): a text of the error envelope that UTF-8 can't write.

JSON carries a lone surrogate (U+D800 to U+DFFF) escaped, so a request can bring one in a field name
or a value. DRF's renderer writes UTF-8, which can't write it: an error that repeated one came out
``500``. ``build_problem`` writes U+FFFD in its place, and the error keeps its status.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.test import Client

from apps.common.api.problems import PROBLEM_CONTENT_TYPE, build_problem, writable

pytestmark = pytest.mark.urls("tests.api.urls_test")

PROBLEMS = "/api/test/problems"
VALID = {"amount": "10.00", "quantities": [1]}
LONE = "Ca\ud800ja"
SHOWN = "Ca\ufffdja"


def refused(client: Client, extra: dict[str, Any]) -> list[dict[str, str]]:
    """The ``errors[]`` of a ``400`` to a body that is valid but for ``extra``."""
    body = json.dumps({**VALID, **extra})
    response = client.post(PROBLEMS, data=body, content_type="application/json")
    assert response.status_code == 400
    assert response["Content-Type"] == PROBLEM_CONTENT_TYPE
    problem = response.json()
    assert problem["code"] == "validation_error"
    assert problem["status"] == 400
    errors: list[dict[str, str]] = problem["errors"]
    return errors


def test_AC_PLT_35_lone_surrogate_in_a_field_name_is_replaced(client: Client) -> None:
    errors = refused(client, {"counts": {LONE: "many"}})

    assert [(error["field"], error["code"]) for error in errors] == [(f"counts.{SHOWN}", "invalid")]


def test_AC_PLT_35_lone_surrogate_in_a_message_is_replaced(client: Client) -> None:
    (error,) = refused(client, {"kind": LONE})

    assert (error["field"], error["code"]) == ("kind", "invalid_choice")
    assert SHOWN in error["message"]
    assert LONE not in error["message"]


def test_AC_PLT_35_build_problem_replaces_lone_surrogates() -> None:
    problem = build_problem(
        code="conflict",
        status=409,
        request_id="request-1",
        detail=f"Ya existe {LONE}.",
        errors=[{"field": LONE, "code": f"code_{LONE}", "message": f"No va: {LONE}."}],
    )

    assert problem["detail"] == f"Ya existe {SHOWN}."
    assert problem["errors"] == [
        {"field": SHOWN, "code": f"code_{SHOWN}", "message": f"No va: {SHOWN}."}
    ]
    assert json.loads(json.dumps(problem, ensure_ascii=False).encode()) == problem


@pytest.mark.parametrize(
    "text",
    ["Sucursal Ñandú", "Caja \U0001f4b3", "a\x00b", "\ufffd", "", "\ud7ff", "\ue000"],
    ids=[
        "accents",
        "outside_the_basic_plane",
        "nul",
        "replacement_character",
        "empty",
        "just_below_the_surrogates",
        "just_above_the_surrogates",
    ],
)
def test_AC_PLT_35_writable_text_is_unchanged(text: str) -> None:
    assert writable(text) == text


def test_AC_PLT_35_each_lone_surrogate_becomes_one_replacement_character() -> None:
    """Both ends of the range (U+D800 and U+DFFF), two in a row, and one at the end."""
    assert writable("\udfff\ud800x\udbff") == "\ufffd\ufffdx\ufffd"
