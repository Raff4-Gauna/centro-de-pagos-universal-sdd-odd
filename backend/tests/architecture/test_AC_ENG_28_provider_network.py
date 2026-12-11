"""AC-ENG-28, RN-ENG-03, RN-ENG-20 (C-13, Q-317, ADR-0013): el adaptador no sale solo a la red.

La regla (``network_rules``) corre sobre el ``apps/`` real (hoy ``providers/fake/``), sobre el árbol
sintético ``synthetic/integrations/providers/acme/`` (que representa
``apps/integrations/providers/acme/``) y sobre módulos sueltos escritos en ``tmp_path``; nada se
importa. Los casos sintéticos fijan las violaciones exactas: una regla que marca todo o nada falla
acá. La validación de ``PROVIDER_SDK_ALLOWLIST`` (vacía) se prueba con entradas sintéticas y un
directorio de ADR descartable, para que no pase en vacío.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.architecture.allowlists import PROVIDER_SDK_ALLOWLIST, SdkEntry
from tests.architecture.ast_rules import SourceTree, real_trees
from tests.architecture.network_rules import (
    FOREIGN,
    NETWORK,
    SDK,
    network_violations,
    provider_sources,
    sdk_allowlist_problems,
)

BACKEND = Path(__file__).resolve().parents[2]
ADR_DIR = BACKEND.parent / "context" / "decisions"
SYNTHETIC = SourceTree(Path(__file__).resolve().parent / "synthetic", "apps")
ACME = "apps/integrations/providers/acme"


def synthetic(rule: str) -> list[tuple[str, int, str]]:
    """(archivo relativo a ``acme/``, línea, símbolo) de las violaciones sintéticas de ``rule``."""
    return sorted(
        (v.path.removeprefix(f"{ACME}/"), v.line, v.symbol)
        for v in network_violations([SYNTHETIC], allowlist=())
        if v.rule == rule and v.path.startswith(f"{ACME}/")
    )


def module(
    tmp_path: Path, relative: str, source: str, allowlist: tuple[SdkEntry, ...] = ()
) -> list[tuple[str, str]]:
    """(regla, símbolo) de ``source`` escrito como ``apps/<relative>`` de un árbol descartable."""
    file = tmp_path / relative
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(source, encoding="utf-8")
    violations = network_violations([SourceTree(tmp_path, "apps")], allowlist=allowlist)
    return [(v.rule, v.symbol) for v in violations]


def test_AC_ENG_28_providers_import_no_network_library_nor_sdk() -> None:
    assert PROVIDER_SDK_ALLOWLIST == ()
    assert network_violations(real_trees(BACKEND), allowlist=PROVIDER_SDK_ALLOWLIST) == []


def test_AC_ENG_28_rule_scans_fake_provider() -> None:
    # La regla no pasa en vacío: escanea el paquete de proveedores y cada archivo del Fake.
    scanned = {source.path for source in provider_sources(real_trees(BACKEND))}
    fake = "apps/integrations/providers/fake"
    assert {
        "apps/integrations/providers/__init__.py",
        f"{fake}/__init__.py",
        f"{fake}/adapter.py",
        f"{fake}/pos.py",
        f"{fake}/variants.py",
        f"{fake}/webhooks.py",
        f"{fake}/world.py",
    } <= scanned
    assert all(path.startswith("apps/integrations/providers/") for path in scanned)


def test_AC_ENG_28_rule_flags_synthetic_violations() -> None:
    assert synthetic(NETWORK) == [
        ("bad_dynamic.py", 9, "requests"),
        ("bad_dynamic.py", 10, "socket"),
        ("bad_httpx.py", 7, "httpx"),
        ("bad_requests.py", 7, "requests.Session"),
        ("bad_socket.py", 7, "socket"),
        ("bad_socket.py", 8, "http.client.HTTPSConnection"),
        ("bad_socket.py", 9, "urllib.request.urlopen"),
    ]
    assert synthetic(FOREIGN) == [
        ("bad_django.py", 7, "django.db.connection"),
        ("bad_django.py", 9, "apps.integrations.models.Integration"),
    ]
    assert synthetic(SDK) == []
    # Stdlib sin red, motor y propio paquete (absoluto, relativo, TYPE_CHECKING) no dan nada.
    scanned = {source.path for source in provider_sources([SYNTHETIC])}
    assert f"{ACME}/ok_clean.py" in scanned
    flagged = {v.path for v in network_violations([SYNTHETIC], allowlist=())}
    assert f"{ACME}/ok_clean.py" not in flagged


PROVIDER_MODULE = "integrations/providers/acme/evasion.py"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import urllib3\n", [(NETWORK, "urllib3")]),
        ("import aiohttp\n", [(NETWORK, "aiohttp")]),
        ("import ssl\n", [(NETWORK, "ssl")]),
        ("import asyncio\n", [(NETWORK, "asyncio")]),
        ("from asyncio import streams\n", [(NETWORK, "asyncio.streams")]),
        ("import http\n", [(NETWORK, "http")]),
        ("from http import HTTPStatus\n", [(NETWORK, "http.HTTPStatus")]),
        ("import urllib.request\n", [(NETWORK, "urllib.request")]),
        ("from urllib import request\n", [(NETWORK, "urllib.request")]),
        ("import urllib\nurllib.request.urlopen\n", [(NETWORK, "urllib.request.urlopen")]),
        ("from smtplib import SMTP\n", [(NETWORK, "smtplib.SMTP")]),
        ("import xmlrpc.client\n", [(NETWORK, "xmlrpc.client")]),
        (
            "from multiprocessing.connection import Client\n",
            [(NETWORK, "multiprocessing.connection.Client")],
        ),
        ("import subprocess\n", [(NETWORK, "subprocess")]),
        # Módulos privados de la stdlib: cerrados en bloque (implementan la red y los procesos).
        ("import _socket\n", [(NETWORK, "_socket")]),
        ("import _ssl\n", [(NETWORK, "_ssl")]),
        ("import _ctypes\n", [(NETWORK, "_ctypes")]),
        ("import _posixsubprocess\n", [(NETWORK, "_posixsubprocess")]),
        ("import _multiprocessing\n", [(NETWORK, "_multiprocessing")]),
        ("import _winapi\n", [(NETWORK, "_winapi")]),
        ("import _overlapped\n", [(NETWORK, "_overlapped")]),
        ("from _asyncio import Future\n", [(NETWORK, "_asyncio.Future")]),
        ("__import__('_socket')\n", [(NETWORK, "_socket")]),
        # Módulos públicos con un cliente o un servidor adentro.
        ("from logging.handlers import HTTPHandler\n", [(NETWORK, "logging.handlers.HTTPHandler")]),
        (
            "import logging\nlogging.handlers.SocketHandler\n",
            [(NETWORK, "logging.handlers.SocketHandler")],
        ),
        ("import logging.config\n", [(NETWORK, "logging.config")]),
        ("from logging.config import listen\n", [(NETWORK, "logging.config.listen")]),
        ("import pydoc\n", [(NETWORK, "pydoc")]),
        ("import idlelib.rpc\n", [(NETWORK, "idlelib.rpc")]),
        ("import ensurepip\n", [(NETWORK, "ensurepip")]),
        ("import venv\n", [(NETWORK, "venv")]),
        ("import pty\n", [(NETWORK, "pty")]),
        ("from xml.sax import parse\n", [(NETWORK, "xml.sax.parse")]),
        ("from xml.dom import pulldom\n", [(NETWORK, "xml.dom.pulldom")]),
        (
            "from xml.dom.xmlbuilder import DOMBuilder\n",
            [(NETWORK, "xml.dom.xmlbuilder.DOMBuilder")],
        ),
        # Un reexport de la red desde el motor tampoco es "el cliente del motor".
        (
            "from apps.integrations.engine.http.client import httpx\n",
            [(NETWORK, "apps.integrations.engine.http.client.httpx")],
        ),
        (
            "from apps.integrations.engine.http import client\nclient.httpx.Client\n",
            [(NETWORK, "apps.integrations.engine.http.client.httpx.Client")],
        ),
        (
            "from apps.integrations.engine.values import socket as s\n",
            [(NETWORK, "apps.integrations.engine.values.socket")],
        ),
        (
            "from apps.integrations.engine import _ssl\n",
            [(NETWORK, "apps.integrations.engine._ssl")],
        ),
        ("from socket import *\n", [(NETWORK, "socket.*")]),
        (
            "__import__('ssl', fromlist=['wrap_socket'])\n",
            [(NETWORK, "ssl"), (NETWORK, "ssl.wrap_socket")],
        ),
        # Un SDK, Django y el núcleo de la app quedan afuera (RN-ENG-03, RN-ENG-20).
        ("import mercadopago\n", [(FOREIGN, "mercadopago")]),
        ("from django.conf import settings\n", [(FOREIGN, "django.conf.settings")]),
        (
            "from apps.common.logging import get_logger\n",
            [(FOREIGN, "apps.common.logging.get_logger")],
        ),
        ("from ...selectors import x\n", [(FOREIGN, "apps.integrations.selectors.x")]),
        # Otro proveedor tampoco: su propio paquete es solo `providers/acme`.
        (
            "from apps.integrations.providers.fake import FakeAdapter\n",
            [(FOREIGN, "apps.integrations.providers.fake")],
        ),
        ("from .. import fake\n", [(FOREIGN, "apps.integrations.providers.fake")]),
        (
            "from apps.integrations.providers import *\n",
            [(FOREIGN, "apps.integrations.providers.*")],
        ),
        (
            "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import httpx\n",
            [(NETWORK, "httpx")],
        ),
        (
            "from django.utils.module_loading import import_string\n"
            "import_string('httpx.Client')\n",
            [(FOREIGN, "django.utils.module_loading.import_string"), (NETWORK, "httpx.Client")],
        ),
        ("from ...... import x\n", [(FOREIGN, "......")]),
    ],
)
def test_AC_ENG_28_evasions_detected(
    tmp_path: Path, source: str, expected: list[tuple[str, str]]
) -> None:
    assert sorted(module(tmp_path, PROVIDER_MODULE, source)) == sorted(expected)


@pytest.mark.parametrize(
    "source",
    [
        "from __future__ import annotations\nimport hashlib, hmac, json, re\n",
        "from urllib.parse import urlencode\nimport urllib.parse\nimport urllib\n",
        "from collections.abc import Mapping\nfrom threading import Lock\nfrom uuid import uuid4\n",
        "from apps.integrations.engine import Operation\nimport apps.integrations.engine.http\n",
        "from apps.integrations.providers.acme.world import World\nfrom . import world\n",
        "from apps.integrations.providers import acme\nimport apps.integrations.providers.acme\n",
        "NAME = 'httpx'\nMODULE = 'apps.integrations.providers.fake'\n",
        "import logging\nfrom concurrent.futures import ThreadPoolExecutor\n"
        "import xml.etree.ElementTree\n",
        "from apps.integrations.engine.http.logging import x\n"
        "from apps.integrations.engine import http\n",
        "from apps.integrations.engine.http.client import EngineHttpClient\n",
    ],
)
def test_AC_ENG_28_allowed_imports_pass(tmp_path: Path, source: str) -> None:
    assert module(tmp_path, PROVIDER_MODULE, source) == []


def test_AC_ENG_28_rule_applies_only_to_providers(tmp_path: Path) -> None:
    # Fuera de providers/ deciden las otras reglas (httpx en engine/http/, Django en loading.py).
    source = "import httpx\nimport socket\nfrom django.db import transaction\n"
    assert module(tmp_path, "integrations/engine/http/x.py", source) == []
    assert module(tmp_path, "charges/providers/x.py", source) == []


def test_RN_ENG_20_sdk_allowlist_entries_cite_adr(tmp_path: Path) -> None:
    # La lista real: hoy vacía; si gana una entrada, su ADR tiene que existir en context/decisions/.
    assert sdk_allowlist_problems(PROVIDER_SDK_ALLOWLIST, ADR_DIR) == []
    # Entradas sintéticas contra un directorio de ADR descartable: la validación no pasa en vacío.
    (tmp_path / "ADR-0099-sdk-acme.md").write_text("# ADR-0099\n", encoding="utf-8")
    ok = SdkEntry("acme", "acme_sdk.signing", "ADR-0099", "firma pura de webhooks (RN-ENG-20)")
    assert sdk_allowlist_problems((ok,), tmp_path) == []
    bad = (
        SdkEntry("acme", "acme_sdk", "ADR-0098", "sin archivo"),
        SdkEntry("acme", "acme_sdk", "ADR-99", "formato"),
        SdkEntry("acme", "acme_sdk", "ADR-0099", " "),
        SdkEntry("acme", "httpx", "ADR-0099", "una biblioteca de red no es un SDK permitido"),
        SdkEntry("acme", "django.db", "ADR-0099", "Django no es un SDK"),
        SdkEntry("Acme-x", "acme_sdk", "ADR-0099", "código de proveedor inválido"),
    )
    problems = sdk_allowlist_problems(bad, tmp_path)
    assert len(problems) == len(bad), problems
    assert all(entry.adr in problem for entry, problem in zip(bad, problems, strict=True))


def test_RN_ENG_20_adr_dir_is_the_repo_decisions_folder() -> None:
    # Fija ADR_DIR: si los ADR se mudan, la validación de la lista no puede quedar mirando la nada.
    if not ADR_DIR.parent.is_dir():
        pytest.skip("context/ no está montado (contenedor local); en CI está el repo entero")
    assert sorted(ADR_DIR.glob("ADR-0013-*.md")), f"no ADR-0013-*.md in {ADR_DIR}"


def test_RN_ENG_20_sdk_entry_is_scoped_to_its_provider(tmp_path: Path) -> None:
    entry = SdkEntry("acme", "acme_sdk", "ADR-0099", "firma pura de webhooks (RN-ENG-20)")
    source = "from acme_sdk.signing import verify\n"
    allowed = module(tmp_path / "a", PROVIDER_MODULE, source, allowlist=(entry,))
    assert allowed == []
    other = module(tmp_path / "b", "integrations/providers/other/x.py", source, allowlist=(entry,))
    assert (FOREIGN, "acme_sdk.signing.verify") in other
    # Una entrada que su proveedor no usa es una entrada muerta y falla.
    assert (SDK, "acme_sdk") in other
