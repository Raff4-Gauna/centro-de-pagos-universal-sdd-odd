"""A rejected request never echoes the secret sent where it does not belong (T-INT-41; AC-INT-07).

The answer names the field, never its value (RN-INT-04, RN-INT-07), and in the routes that take
credentials not even the name of an unknown field, which may be the secret (Q-443 a)). The secret
comes as another field, as the name of one, in a body that is not JSON, in the path, in the query or
in a text that PostgreSQL cannot keep (U+0000 or a lone surrogate).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from tests.integrations.security.leaks import SpyAdapter, core_of
from tests.integrations.security.scene import Scene

pytestmark = pytest.mark.django_db

_TOKEN = {"api_token": "fake-0000"}
MISPLACED: dict[str, Callable[[str], Any]] = {
    "malformed": lambda secret: {"credentials": {"api_token": f"{secret}!"}},
    "section_is_text": lambda secret: {"credentials": secret},
    "section_is_list": lambda secret: {"credentials": [secret]},
    "nested": lambda secret: {"credentials": {"api_token": {"value": secret}}},
    "unknown_field": lambda secret: {"credentials": {**_TOKEN, "otro": secret}},
    "unknown_name": lambda secret: {"credentials": {**_TOKEN, secret: "x"}},
    "unknown_name_like_a_field": lambda secret: {
        "credentials": {**_TOKEN, core_of(secret).lower(): "x"}
    },
    "configuration": lambda secret: {"configuration": {"max_items": secret, "amount_hint": secret}},
    "long_text": lambda secret: {"configuration": {"statement_label": secret}},
    "provider_code": lambda secret: {"provider_code": secret},
    "environment": lambda secret: {"environment": secret},
    "long_name": lambda secret: {"name": secret * 5},
    "top_level": lambda secret: {"api_token": secret},
    "top_level_name": lambda secret: {secret: "x"},
    "top_level_name_like_a_field": lambda secret: {core_of(secret).lower(): "x"},
    "configuration_name_like_a_field": lambda secret: {
        "configuration": {core_of(secret).lower(): "x"}
    },
    "nul": lambda secret: {"credentials": {**_TOKEN, "webhook_secret": f"{secret}\x00"}},
    "surrogate": lambda secret: {"credentials": {**_TOKEN, "webhook_secret": f"{secret}\ud800"}},
    "unknown_name_surrogate": lambda secret: {"credentials": {**_TOKEN, f"{secret}\ud800": "x"}},
    "top_level_name_surrogate": lambda secret: {f"{secret}\ud800": "x"},
    "configuration_nul": lambda secret: {
        "configuration": {"statement_label": f"{secret[:16]}\x00"}
    },
    "name_of_integration_nul": lambda secret: {"name": f"{secret}\x00"},
}


@pytest.mark.parametrize("case", MISPLACED)
def test_AC_INT_07_rejected_create_does_not_echo_the_secret(scene: Scene, case: str) -> None:
    response = scene.create(**{"credentials": _TOKEN, **MISPLACED[case](scene.new["api_token"])})

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    assert SpyAdapter.received == []
    scene.assert_no_leak()


SECTION_CASES = [
    "malformed",
    "section_is_text",
    "section_is_list",
    "nested",
    "unknown_field",
    "unknown_name",
    "unknown_name_like_a_field",
    "top_level",
    "top_level_name",
    "top_level_name_like_a_field",
    "nul",
    "surrogate",
    "unknown_name_surrogate",
    "top_level_name_surrogate",
]


@pytest.mark.parametrize("action", ["replace", "reactivate"])
@pytest.mark.parametrize("case", SECTION_CASES)
def test_AC_INT_07_rejected_set_does_not_echo_the_secret(
    scene: Scene, action: str, case: str
) -> None:
    scene.created()
    if action == "reactivate":
        assert scene.on("disconnect/", {}).status_code == 200
    body = {"credentials": _TOKEN, **MISPLACED[case](scene.new["api_token"])}

    path, method = ("credentials/", "put") if action == "replace" else ("reactivate/", "post")
    response = scene.on(path, body, method)

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    if "name" in case:  # the name of a field is not repeated either: only where it was (Q-443 a))
        where = "non_field_errors" if case.startswith("top_level") else "credentials"
        assert [(e["field"], e["code"]) for e in response.json()["errors"]] == [
            (where, "unknown_field")
        ]
    assert SpyAdapter.received == [scene.old]
    scene.assert_no_leak()


def test_RN_INT_04_rejected_status_filter_is_invalid_without_the_value(scene: Scene) -> None:
    response = scene.call("get", "?status=otro-valor")

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    [error] = response.json()["errors"]
    assert (error["field"], error["code"]) == ("status", "invalid")
    assert "otro-valor" not in response.content.decode()


@pytest.mark.parametrize(
    "case",
    ["edit", "edit_name", "edit_key", "replace", "reactivate", "not_json", "path", "query", "page"],
)
def test_AC_INT_07_rejected_request_does_not_echo_the_secret(scene: Scene, case: str) -> None:
    scene.created()
    secret = scene.new["api_token"]
    requests: dict[str, Callable[[], Any]] = {
        "edit": lambda: scene.on("", {"credentials": scene.new}, "patch"),
        "edit_name": lambda: scene.on("", {"name": f"{secret}\ud800"}, "patch"),
        "edit_key": lambda: scene.on("", {f"{secret}\ud800": "x"}, "patch"),
        "replace": lambda: scene.on(
            "credentials/", {"credentials": {"api_token": [secret]}}, "put"
        ),
        "reactivate": lambda: scene.on("reactivate/", {"credentials": scene.new}),
        "not_json": lambda: scene.on("credentials/", f'{{"credentials": {secret}', "put"),
        "path": lambda: scene.call("post", f"{secret}/test-connection/"),
        "page": lambda: scene.call("get", f"?page={secret}"),
        "query": lambda: scene.call("get", f"?status={secret}"),
    }

    assert requests[case]().status_code in {400, 404, 409}
    assert SpyAdapter.received == [scene.old]
    scene.assert_no_leak()
