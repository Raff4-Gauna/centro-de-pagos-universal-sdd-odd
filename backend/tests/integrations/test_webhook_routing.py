"""The webhook route key lookup for SPEC-07 (RN-INT-27, RF-INT-14, design.md §5.2, T-INT-12).

``find_by_webhook_route_key(key)`` runs before the tenant is known: one row by equality, whatever
its organization, and only ``(organization_id, integration_id)`` comes out. It goes through
``Integration.objects.by_webhook_route_key``, a read-only model scope that the architecture test
allows in ``selectors/webhook_routing.py`` only. The key never reaches a log, an exception or a
``repr`` (``C-16``). Nothing under ``tmp_path`` is imported.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest

from apps.common.tenancy.querysets import TenantScopeError
from apps.integrations.models import Integration
from apps.integrations.selectors.webhook_routing import (
    RoutedIntegration,
    find_by_webhook_route_key,
)
from tests.architecture.allowlists import (
    MODEL_SCOPES,
    RESTRICTED_SCOPE_ALLOWLIST,
    RESTRICTED_SCOPES,
    AllowEntry,
)
from tests.architecture.ast_rules import SourceTree, real_trees
from tests.architecture.tenant_rules import restricted_scope_violations
from tests.integrations.test_integration_constraints import DISCONNECTED, INACTIVE, insert
from tests.tenancy.locking import new_org

SELECTOR = "apps/integrations/selectors/webhook_routing.py"
SYMBOL = "Integration.objects.by_webhook_route_key"
CALL = "Integration.objects.by_webhook_route_key(key).first()\n"


# --- AC-INT-41: the lookup (database) ---


@pytest.mark.django_db
def test_AC_INT_41_lookup_finds_integration_by_key(caplog: pytest.LogCaptureFixture) -> None:
    org_a, org_b = new_org("A"), new_org("B")
    of_a, of_b = insert(org_a, "Uno"), insert(org_b, "Uno")

    caplog.set_level(logging.DEBUG)
    # No tenant is active: SPEC-07 asks before it knows the organization.
    found_b = find_by_webhook_route_key(of_b.webhook_route_key)
    found_a = find_by_webhook_route_key(of_a.webhook_route_key)

    assert found_b == RoutedIntegration(organization_id=org_b.id, integration_id=of_b.id)
    assert found_a == RoutedIntegration(organization_id=org_a.id, integration_id=of_a.id)
    for key in (of_a.webhook_route_key, of_b.webhook_route_key):
        assert key not in caplog.text
        assert key not in repr(found_a) + repr(found_b)


@pytest.mark.django_db
def test_AC_INT_41_unknown_key_returns_none() -> None:
    integration = insert(new_org("A"))

    assert find_by_webhook_route_key("x" * 43) is None
    assert find_by_webhook_route_key("") is None
    # A prefix or another case is another key: equality only.
    assert find_by_webhook_route_key(integration.webhook_route_key[:-1]) is None
    assert find_by_webhook_route_key(integration.webhook_route_key.swapcase()) is None


@pytest.mark.django_db
@pytest.mark.parametrize("state", [INACTIVE, DISCONNECTED], ids=["inactive", "disconnected"])
def test_AC_INT_41_lookup_does_not_filter_by_status(state: dict[str, Any]) -> None:
    """design.md §5.2 and §3.6 (row of SPEC-07): one row by equality; what to answer for an
    integration that is not active is SPEC-07's (spec §12, RN-INT-15), not the lookup's."""
    org = new_org("A")
    integration = insert(org, **state)

    found = find_by_webhook_route_key(integration.webhook_route_key)

    assert found == RoutedIntegration(organization_id=org.id, integration_id=integration.id)


@pytest.mark.django_db
def test_RN_INT_27_scope_is_read_only() -> None:
    integration = insert(new_org("A"))
    rows = Integration.objects.by_webhook_route_key(integration.webhook_route_key)

    with pytest.raises(TenantScopeError) as raised:
        rows.update(name="Otra")
    assert integration.webhook_route_key not in str(raised.value)
    assert integration.webhook_route_key not in repr(rows._scope)


@pytest.mark.parametrize("key", [None, 1, b"key"])
def test_RN_INT_27_scope_needs_a_string(key: object) -> None:
    with pytest.raises(TypeError) as raised:
        Integration.objects.by_webhook_route_key(key)  # type: ignore[arg-type]
    assert repr(key) not in str(raised.value)


# --- RN-INT-27: the scope is allowed in its selector only (architecture) ---


def tree_with(tmp_path: Path, relative: str, body: str) -> SourceTree:
    file = tmp_path / relative
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(body, encoding="utf-8")
    return SourceTree(tmp_path, "apps")


@pytest.mark.parametrize(
    ("relative", "body", "symbol"),
    [
        ("integrations/selectors/integrations.py", CALL, SYMBOL),
        ("integrations/services/webhook_key.py", CALL, SYMBOL),
        (
            "webhooks/api/views.py",
            "I = Integration\nI.objects.by_webhook_route_key(k)\n",
            "I.objects.by_webhook_route_key",
        ),
        (
            "webhooks/api/views.py",
            "getattr(qs, 'by_webhook_route_key')(k)\n",
            "getattr(qs, 'by_webhook_route_key')",
        ),
    ],
    ids=["other-selector", "service", "alias", "getattr"],
)
def test_RN_INT_27_scope_outside_webhook_routing_fails(
    tmp_path: Path, relative: str, body: str, symbol: str
) -> None:
    tree = tree_with(tmp_path / "x", relative, body)
    violations = restricted_scope_violations([tree], RESTRICTED_SCOPE_ALLOWLIST)
    violations = [v for v in violations if v.line]  # the selector's entry is dead in this tree
    assert [(v.path, v.symbol) for v in violations] == [(f"apps/{relative}", symbol)]


def test_RN_INT_27_scope_only_allowed_in_webhook_routing() -> None:
    assert "by_webhook_route_key" in RESTRICTED_SCOPES
    assert MODEL_SCOPES["integrations.Integration"] == frozenset({"by_webhook_route_key"})
    owners = [label for label, scopes in MODEL_SCOPES.items() if "by_webhook_route_key" in scopes]
    assert owners == ["integrations.Integration"]

    trees = real_trees(Path(__file__).resolve().parents[2])
    assert restricted_scope_violations(trees, RESTRICTED_SCOPE_ALLOWLIST) == []
    [entry] = [e for e in RESTRICTED_SCOPE_ALLOWLIST if e.symbol == SYMBOL]
    assert (entry.path, entry.count) == (SELECTOR, 1)
    assert entry.reason


def test_RN_INT_27_second_use_in_the_selector_fails(tmp_path: Path) -> None:
    entry = AllowEntry(SELECTOR, SYMBOL, "§5.2", count=1)
    tree = tree_with(tmp_path, "integrations/selectors/webhook_routing.py", CALL + CALL)
    [extra] = restricted_scope_violations([tree], (entry,))
    assert extra.msg == "allowlist entry expects 1 occurrence(s), found 2"
