"""Un adaptador no sale a la red por su cuenta (AC-ENG-28, RN-ENG-03, RN-ENG-20; design §3.10).

Su propio módulo, como ``engine_rules.py`` (C-14): reusa la lectura de imports de ``ast_rules``
(``import``, ``from`` relativo resuelto, ``import_module``/``__import__``/``import_string`` con
literal y cadenas de atributos desde un nombre importado) más el ``from x import *`` de
``engine_rules``. Nada se importa: los árboles sintéticos pueden nombrar paquetes que no existen.

``network_violations``, en ``apps/integrations/providers/**`` (el ``__init__.py`` del paquete
incluido): un archivo solo puede importar

- la stdlib (``sys.stdlib_module_names``; ``__future__`` incluido) **salvo** ``NETWORK_STDLIB``;
- ``apps.integrations.engine`` y sus submódulos (el cliente HTTP del motor, ADR-0013);
- su propio paquete, ``apps.integrations.providers.<código>`` (otro proveedor, no);
- las entradas de ``allowlists.PROVIDER_SDK_ALLOWLIST`` de su proveedor (vacía; cada una cita su
  ADR, C-13; ``sdk_allowlist_problems`` lo valida).

Todo lo demás es ``FOREIGN`` (``django.*``, ``apps.*`` ajenos, un SDK sin ADR, un import relativo
sin resolver), salvo la red, que es ``NETWORK``: ``NETWORK_STDLIB`` y ``HTTP_LIBRARIES``. Los
imports bajo ``if TYPE_CHECKING:`` cuentan, como en AC-ENG-03: la frontera es de dependencia.

``NETWORK_STDLIB`` es una lista cerrada, por prefijo (``http`` cubre ``http.client`` y también
``http.HTTPStatus``, como pide el design §3.10; los códigos de estado los da el motor):

- sockets y TLS: ``socket``, ``ssl``, ``socketserver``, ``select``, ``selectors``;
- clientes y servidores de protocolos: ``http``, ``urllib.request``/``urllib.response``/
  ``urllib.robotparser`` (``urllib.parse`` y ``urllib.error`` no abren nada), ``ftplib``,
  ``smtplib``, ``smtpd``, ``poplib``, ``imaplib``, ``nntplib``, ``telnetlib``, ``xmlrpc``,
  ``wsgiref``, ``webbrowser``;
- E/S asíncrona: ``asyncio`` entero (sus *streams* y transportes son red y un adaptador es
  síncrono), ``asyncore``, ``asynchat``;
- otros procesos, que pueden hablar por red: ``multiprocessing`` entero (``connection`` y
  ``managers`` usan sockets), ``subprocess`` (un ``curl``), ``ctypes`` (la libc directa),
  ``pty``, ``venv`` y ``ensurepip`` (corren pip);
- módulos públicos con un cliente o un servidor adentro: ``logging.handlers`` (``HTTPHandler``,
  ``SocketHandler``, ``SMTPHandler``…; también por cadena: ``import logging`` y
  ``logging.handlers.X``), ``logging.config`` (``listen`` abre un socket), ``pydoc`` (su servidor
  HTTP), ``idlelib`` (RPC por socket), ``xml.sax`` y ``xml.dom.pulldom``/``xml.dom.xmlbuilder``
  (abren con ``urlopen`` un *system id* que sea URL; ``xml.etree`` queda permitido);
- **todo módulo privado de la stdlib** (nombre que empieza con ``_``, salvo ``__future__``): son
  las implementaciones de lo anterior (``_socket``, ``_ssl``, ``_ctypes``, ``_posixsubprocess``,
  ``_multiprocessing``, ``_winapi``, ``_overlapped``, ``_asyncio``…) y un adaptador no los
  necesita; se cierran en bloque en vez de enumerarlos.

``mailbox``, ``email``, ``logging`` (sin ``handlers``/``config``) y ``concurrent.futures`` quedan
permitidos: no abren red por sí mismos.

**Reexport desde el motor:** ``from apps.integrations.engine.http.client import httpx`` (o la
cadena ``client.httpx.Client``) es ``NETWORK``: un nombre importado desde el motor cuyo segmento,
después de ``apps.integrations.engine``, es una biblioteca de red (``HTTP_LIBRARIES``), un módulo de
red de un solo segmento de ``NETWORK_STDLIB`` o un privado de la stdlib.

Huecos conocidos, además de los de ``ast_rules``: ``os.system``/``os.popen``/``os.exec*`` (``os``
es stdlib permitida), ``concurrent.futures.ProcessPoolExecutor``, un SDK permitido que por dentro
abra la red (por eso cada entrada exige un ADR que lo descarte), un ``import *`` de un módulo
propio que reexporta lo prohibido, y un reexport del motor con otro nombre (``import httpx as
h`` en el motor e ``import h`` acá) o con el nombre de un paquete del propio motor (``http``,
``logging``: ``engine/http/`` y ``engine/http/logging.py`` existen).
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

from tests.architecture.allowlists import SdkEntry
from tests.architecture.ast_rules import (
    PROVIDERS,
    SourceFile,
    SourceTree,
    Violation,
    iter_sources,
    provider_of,
)
from tests.architecture.engine_rules import ENGINE, targets, within

NETWORK = "AC-ENG-28/network"
FOREIGN = "AC-ENG-28/foreign"
SDK = "RN-ENG-20/sdk"

STDLIB = frozenset(sys.stdlib_module_names)
NETWORK_STDLIB = (
    *("socket", "ssl", "socketserver", "select", "selectors"),
    *("http", "urllib.request", "urllib.response", "urllib.robotparser"),
    *("ftplib", "smtplib", "smtpd", "poplib", "imaplib", "nntplib", "telnetlib", "xmlrpc"),
    *("wsgiref", "webbrowser"),
    *("asyncio", "asyncore", "asynchat"),
    *("multiprocessing", "subprocess", "ctypes", "pty", "venv", "ensurepip"),
    *("logging.handlers", "logging.config", "pydoc", "idlelib"),
    *("xml.sax", "xml.dom.pulldom", "xml.dom.xmlbuilder"),
)
# Bibliotecas de cliente HTTP de terceros: sin esta lista caerían igual en FOREIGN; acá solo
# cambian la etiqueta y el mensaje, para que el reporte diga qué pasó.
HTTP_LIBRARIES = (
    *("httpx", "httpcore", "requests", "urllib3", "aiohttp", "httplib2", "pycurl"),
    *("websocket", "websockets", "grpc", "boto3", "botocore"),
)
# Segmentos que, importados desde el motor, son un reexport de la red (``http``/``logging`` no:
# son paquetes del propio motor).
REEXPORTED = frozenset(
    {*HTTP_LIBRARIES, *(m for m in NETWORK_STDLIB if "." not in m)} - {"http", "logging"}
)
ADR_ID = re.compile(r"ADR-\d{4}")
PROVIDER_CODE = re.compile(r"[a-z][a-z0-9_]*")


def provider_sources(trees: Iterable[SourceTree]) -> Iterator[SourceFile]:
    return (source for source in iter_sources(trees) if within(source.module, PROVIDERS))


def is_private_stdlib(name: str) -> bool:
    return name.startswith("_") and name != "__future__" and name in STDLIB


def is_network(target: str) -> bool:
    if is_private_stdlib(target.split(".")[0]):
        return True
    return any(within(target, module) for module in (*NETWORK_STDLIB, *HTTP_LIBRARIES))


def engine_reexport(target: str) -> bool:
    """``apps.integrations.engine.<...>.httpx``: un nombre de red sacado del motor."""
    tail = target[len(ENGINE) + 1 :].split(".") if target != ENGINE else []
    return any(part in REEXPORTED or is_private_stdlib(part) for part in tail)


def provider_rule(
    own: str | None, target: str, resolved: bool, sdks: Sequence[SdkEntry]
) -> tuple[str, str] | None:
    """(regla, mensaje) que viola ``target`` importado desde un archivo del proveedor ``own``."""
    if not resolved:
        return FOREIGN, "relative import that cannot be resolved inside the tree"
    if within(target, ENGINE) and engine_reexport(target):
        return NETWORK, "a network module re-exported by the engine (RN-ENG-20, ADR-0013)"
    if within(target, ENGINE) or (own and within(target, f"{PROVIDERS}.{own}")):
        return None
    if is_network(target):
        return NETWORK, "network outside the engine HTTP client (RN-ENG-20, ADR-0013)"
    if target.split(".")[0] in STDLIB:
        return None
    if any(entry.provider == own and within(target, entry.module) for entry in sdks):
        return None
    if within(target, "django") or within(target, "apps"):
        return FOREIGN, "an adapter sees neither Django nor the core (RN-ENG-03)"
    return FOREIGN, "SDK or library without an ADR in PROVIDER_SDK_ALLOWLIST (RN-ENG-20, C-13)"


def network_violations(
    trees: Iterable[SourceTree], allowlist: Sequence[SdkEntry]
) -> list[Violation]:
    """AC-ENG-28. Una entrada de ``allowlist`` que su proveedor no importa es una entrada muerta."""
    violations: set[Violation] = set()
    used: set[SdkEntry] = set()
    for source in provider_sources(trees):
        own = provider_of(source.module)
        for line, target, resolved in targets(source):
            used.update(
                e for e in allowlist if e.provider == own and resolved and within(target, e.module)
            )
            if (found := provider_rule(own, target, resolved, allowlist)) is not None:
                rule, msg = found
                violations.add(Violation(source.path, line, rule, target, msg))
    for entry in set(allowlist) - used:
        path = f"{PROVIDERS.replace('.', '/')}/{entry.provider}"
        msg = "dead SDK allowlist entry: its provider does not import it"
        violations.add(Violation(path, 0, SDK, entry.module, msg))
    return sorted(violations)


def sdk_entry_problems(entry: SdkEntry, adr_dir: Path) -> list[str]:
    problems: list[str] = []
    if not PROVIDER_CODE.fullmatch(entry.provider):
        problems.append("provider is not a provider code (folder under providers/)")
    head = entry.module.split(".")[0]
    if not entry.module or is_network(entry.module) or head in STDLIB:
        problems.append("module is empty, the stdlib or a network library")
    elif within(entry.module, "django") or within(entry.module, "apps"):
        problems.append("module is Django or the project itself, not an SDK")
    if not ADR_ID.fullmatch(entry.adr):
        problems.append("adr is not ADR-NNNN")
    elif not sorted(adr_dir.glob(f"{entry.adr}-*.md")):
        problems.append(f"no {entry.adr}-*.md in {adr_dir.name}/")
    if not entry.reason.strip():
        problems.append("entry without a reason")
    return problems


def sdk_allowlist_problems(entries: Sequence[SdkEntry], adr_dir: Path) -> list[str]:
    """RN-ENG-20, C-13: una línea por entrada con problemas; cada entrada cita un ADR existente."""
    return [
        f"{entry.adr} {entry.provider}/{entry.module}: {'; '.join(problems)}"
        for entry in entries
        if (problems := sdk_entry_problems(entry, adr_dir))
    ]
