"""AC-ENG-03 y AC-ENG-07 (RN-ENG-04, RN-ENG-10, C-02, C-09): la frontera del motor de integraciones.

Las reglas (``engine_rules``) corren sobre el ``apps/`` y ``config/`` reales, sobre el árbol
sintético de ``synthetic/integrations/engine/`` (que representa ``apps/integrations/engine/``) y
sobre módulos sueltos escritos en ``tmp_path``; nada se importa. Los casos sintéticos fijan las
violaciones exactas: una regla que marca todo o nada falla acá. La parte de AC-ENG-03 que dice
"nada fuera de ``providers/`` importa ``providers/*``" es la regla de AC-PLT-14, que se vuelve a
correr acá sobre el código real con su allowlist vacía (el registro se llena desde settings).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.architecture.allowlists import ADAPTER_IMPORT_ALLOWLIST, FLOAT_ALLOWLIST
from tests.architecture.ast_rules import (
    SourceTree,
    Violation,
    adapter_boundary_violations,
    real_trees,
)
from tests.architecture.engine_rules import (
    CORE,
    DJANGO,
    HTTPX,
    TRANSPORT,
    engine_boundary_violations,
    engine_float_violations,
    engine_sources,
    replace_transport_violations,
)

BACKEND = Path(__file__).resolve().parents[2]
SYNTHETIC = SourceTree(Path(__file__).resolve().parent / "synthetic", "apps")
SYNTHETIC_ENGINE = "apps/integrations/engine"
CLIENT = "apps.integrations.engine.http.client"


def by_rule(violations: list[Violation], rule: str) -> list[Violation]:
    return [v for v in violations if v.rule == rule]


def synthetic(rule: str) -> list[tuple[str, int, str]]:
    """(archivo relativo al motor, línea, símbolo) de las violaciones sintéticas de ``rule``."""
    violations = [
        *engine_boundary_violations([SYNTHETIC]),
        *replace_transport_violations([SYNTHETIC]),
    ]
    return sorted(
        (v.path.removeprefix(f"{SYNTHETIC_ENGINE}/"), v.line, v.symbol)
        for v in by_rule(violations, rule)
        if v.path.startswith(SYNTHETIC_ENGINE)
    )


def module(tmp_path: Path, relative: str, source: str) -> list[tuple[str, str]]:
    """(regla, símbolo) de ``source`` escrito como ``apps/<relative>`` de un árbol descartable."""
    file = tmp_path / relative
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(source, encoding="utf-8")
    trees = [SourceTree(tmp_path, "apps")]
    violations = [*engine_boundary_violations(trees), *replace_transport_violations(trees)]
    return [(v.rule, v.symbol) for v in violations]


def test_AC_ENG_03_engine_does_not_import_core_layers_or_providers() -> None:
    trees = real_trees(BACKEND)
    scanned = {source.path for source in engine_sources(trees)}
    assert "apps/integrations/engine/registry.py" in scanned, "la regla no escaneó el motor"
    assert by_rule(engine_boundary_violations(trees), CORE) == []
    # Nada fuera de providers/<x>/ importa providers.<x> (AC-PLT-14); el registro no necesita
    # excepciones porque carga las clases por su ruta desde settings (RF-ENG-01, Q-318).
    assert ADAPTER_IMPORT_ALLOWLIST == ()
    assert adapter_boundary_violations(trees, allowlist=ADAPTER_IMPORT_ALLOWLIST) == []


def test_AC_ENG_03_django_only_in_loading() -> None:
    trees = real_trees(BACKEND)
    scanned = {source.path for source in engine_sources(trees)}
    assert "apps/integrations/engine/loading.py" in scanned
    assert by_rule(engine_boundary_violations(trees), DJANGO) == []


def test_AC_ENG_03_httpx_only_in_engine_http() -> None:
    trees = real_trees(BACKEND)
    scanned = {source.path for source in engine_sources(trees)}
    assert "apps/integrations/engine/http/client.py" in scanned
    assert by_rule(engine_boundary_violations(trees), HTTPX) == []


def test_AC_ENG_03_replace_transport_only_in_tests() -> None:
    # El gancho de tests del cliente HTTP (seguimiento de #231): con un transporte inyectado httpx
    # ignora `verify` y los proxies, así que el código de producción no lo puede importar.
    assert replace_transport_violations(real_trees(BACKEND)) == []
    assert synthetic(TRANSPORT) == [
        ("bad_transport_hook.py", 7, f"{CLIENT}.replace_transport"),
    ]


def test_AC_ENG_03_rule_flags_synthetic_violations() -> None:
    assert synthetic(CORE) == [
        ("bad_core_imports.py", 9, "django.db.transaction"),
        ("bad_core_imports.py", 11, "apps.integrations.models"),
        ("bad_core_imports.py", 12, "apps.integrations.providers.fake"),
        ("bad_core_imports.py", 14, "apps.integrations.selectors"),
        ("bad_core_imports.py", 15, "apps.integrations.providers.fake"),
        ("bad_core_imports.py", 17, "apps.integrations.services"),
        ("loading.py", 8, "django.db.connection"),
    ]
    assert synthetic(DJANGO) == [("bad_django.py", 7, "django.conf.settings")]
    assert synthetic(HTTPX) == [("bad_httpx.py", 7, "httpx")]
    # Un módulo limpio, Django en loading.py y httpx en http/ no dan nada.
    flagged = {path for rule in (CORE, DJANGO, HTTPX, TRANSPORT) for path, _, _ in synthetic(rule)}
    assert flagged == {
        "bad_core_imports.py",
        "bad_django.py",
        "bad_httpx.py",
        "bad_transport_hook.py",
        "loading.py",
    }
    scanned = {source.path for source in engine_sources([SYNTHETIC])}
    assert {f"{SYNTHETIC_ENGINE}/ok_clean.py", f"{SYNTHETIC_ENGINE}/http/ok_client.py"} <= scanned


ENGINE_MODULE = "integrations/engine/evasion.py"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("from .. import models\n", [(CORE, "apps.integrations.models")]),
        ("from ..domain.money import x\n", [(CORE, "apps.integrations.domain.money.x")]),
        ("from ..api import views\n", [(CORE, "apps.integrations.api.views")]),
        ("from ..providers import *\n", [(CORE, "apps.integrations.providers.*")]),
        ("from apps.integrations.models import *\n", [(CORE, "apps.integrations.models.*")]),
        (
            "import apps.integrations\napps.integrations.models.Integration\n",
            [
                (CORE, "apps.integrations.models.Integration"),
            ],
        ),
        # La frontera es de dependencia entre módulos: un import bajo TYPE_CHECKING también cuenta.
        (
            "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n"
            "    from apps.integrations.models import Integration\n",
            [(CORE, "apps.integrations.models.Integration")],
        ),
        ("__import__('django.db')\n", [(CORE, "django.db")]),
        ("import django\n", [(DJANGO, "django")]),
        (
            "from importlib import import_module\nimport_module('.http.client', __package__)\n",
            [],
        ),
        (
            "from django.utils.module_loading import import_string\n"
            "import_string('httpx.Client')\n",
            [
                (DJANGO, "django.utils.module_loading.import_string"),
                (HTTPX, "httpx.Client"),
            ],
        ),
        # Por encima de `apps` no hay paquete: no se puede resolver y se informa como tal.
        ("from .... import x\n", [(CORE, "....")]),
    ],
)
def test_AC_ENG_03_evasions_detected(
    tmp_path: Path, source: str, expected: list[tuple[str, str]]
) -> None:
    assert sorted(module(tmp_path, ENGINE_MODULE, source)) == sorted(expected)


@pytest.mark.parametrize(
    "source",
    [
        "from apps.integrations.engine.errors import ContractValueError\n",
        "from . import values\nfrom .dto import refs\n",
        "from apps.common.logging import get_logger\n",
        "import apps.integrations.modelsx\nimport httpxx\nimport djangox\n",
        "NAME = 'apps.integrations.providers.fake'\n",
    ],
)
def test_AC_ENG_03_allowed_imports_pass(tmp_path: Path, source: str) -> None:
    assert module(tmp_path, ENGINE_MODULE, source) == []


def test_AC_ENG_03_rule_applies_only_to_the_engine(tmp_path: Path) -> None:
    # Fuera del motor, Django y httpx son de la capa que corresponda; el motor de otra app tampoco.
    source = (
        "import httpx\nfrom django.db import transaction\nfrom apps.integrations import models\n"
    )
    assert module(tmp_path, "integrations/services/x.py", source) == []
    assert module(tmp_path, "charges/engine/x.py", source) == []


@pytest.mark.parametrize(
    "source",
    [
        "from apps.integrations.engine.http.client import replace_transport\n",
        "from apps.integrations.engine.http import client\nclient.replace_transport(None)\n",
        "from apps.integrations.engine.http.client import *\n",
        "from importlib import import_module\n"
        "import_module('apps.integrations.engine.http.client').replace_transport\n",
    ],
)
def test_AC_ENG_03_replace_transport_evasions_detected(tmp_path: Path, source: str) -> None:
    flagged = [rule for rule, _ in module(tmp_path / "prod", "charges/services/x.py", source)]
    assert flagged == [TRANSPORT]
    # Los tests (un segmento `tests` en la ruta) sí pueden usar el gancho.
    assert module(tmp_path / "tests", "charges/tests/test_x.py", source) == []


def test_AC_ENG_07_float_rule_scans_engine(tmp_path: Path) -> None:
    trees = real_trees(BACKEND)
    scanned = {source.path for source in engine_sources(trees)}
    assert {"apps/integrations/engine/dto/charges.py", "apps/integrations/engine/values.py"} <= (
        scanned
    ), "la regla de float no incluye el motor: pasaría en vacío"
    assert engine_float_violations(trees, allowlist=FLOAT_ALLOWLIST) == []
    assert [
        (v.path, v.line, v.symbol) for v in engine_float_violations([SYNTHETIC], allowlist=())
    ] == [(f"{SYNTHETIC_ENGINE}/bad_float.py", 11, "float(amount)")]
    # Las mismas evasiones que AC-PLT-31, en cualquier subpaquete del motor (no solo en domain/).
    file = tmp_path / "integrations" / "engine" / "http" / "x.py"
    file.parent.mkdir(parents=True)
    file.write_text("from builtins import float as f\nf(x)\ntotal: float = 0\n", encoding="utf-8")
    violations = engine_float_violations([SourceTree(tmp_path, "apps")], allowlist=())
    assert [(v.line, v.symbol) for v in violations] == [(2, "f(x)")]
