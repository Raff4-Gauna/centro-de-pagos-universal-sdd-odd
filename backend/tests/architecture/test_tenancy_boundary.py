"""``apps.tenancy`` imports no business module (Q-434, ADR-0011): they depend on it.

What it needs from them (the actions its ``allowed_actions`` also bring) comes by settings
(``TENANCY_ORGANIZATION_ACTIONS``). Same rule as ``test_identity_boundaries.py``, whose own tests
prove that it sees every form of import.

It only sees imports: a model reached through Django's registry
(``django.apps.apps.get_model("integrations", ...)``) is not flagged.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.architecture.ast_rules import SourceTree, iter_sources
from tests.architecture.test_identity_boundaries import BACKEND, imported_names

TENANCY = SourceTree(BACKEND / "apps" / "tenancy", "apps.tenancy")
ALLOWED_APPS = frozenset({"common", "identity", "tenancy"})


def foreign_apps(tree: SourceTree) -> set[tuple[str, str]]:
    return {
        (source.path, name)
        for source in iter_sources([tree])
        for name in imported_names(source)
        if name.startswith("apps.") and name.split(".")[1] not in ALLOWED_APPS
    }


def test_Q_434_tenancy_does_not_import_other_modules() -> None:
    paths = {source.path for source in iter_sources([TENANCY])}
    assert "apps/tenancy/api/serializers/organizations.py" in paths
    assert foreign_apps(TENANCY) == set()


@pytest.mark.parametrize(
    ("source", "name"),
    [
        (
            "from apps.integrations.domain.permissions import ORGANIZATION_ACTIONS\n",
            "apps.integrations.domain.permissions.ORGANIZATION_ACTIONS",
        ),
        ("def f():\n    import apps.charges.models\n", "apps.charges.models"),
        ("from apps import integrations\n", "apps.integrations"),
    ],
)
def test_Q_434_boundary_rule_flags_other_modules(tmp_path: Path, source: str, name: str) -> None:
    (tmp_path / "evasion.py").write_text(source, encoding="utf-8")
    tree = SourceTree(tmp_path, "apps.tenancy")
    assert foreign_apps(tree) == {("apps/tenancy/evasion.py", name)}
