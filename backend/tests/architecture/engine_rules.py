"""Fronteras del motor de integraciones, en el AST (AC-ENG-03, AC-ENG-07; SPEC-03 design §3.10).

Su propio módulo para que ``ast_rules.py`` y ``money_rules.py`` sigan chicos (C-14): reusa su
lectura de imports (``import``, ``from`` relativo resuelto, ``import_module``/``__import__``/
``import_string`` con literal y cadenas de atributos desde un ancestro importado) y su detección de
``float``. Nada se importa: los árboles sintéticos pueden nombrar paquetes que no existen.

- **AC-ENG-03** (``engine_boundary_violations``), en ``apps/integrations/engine/**``:
  ``CORE``: no importa ``apps.integrations.{models,services,selectors,api,domain}``, ni
  ``apps.integrations.providers``, ni ``django.db`` (tampoco desde ``loading.py``); un import
  relativo que no se puede resolver cae acá. ``DJANGO``: ``django.*`` solo en ``engine/loading.py``.
  ``HTTPX``: ``httpx`` solo en ``engine/http/``. Los imports bajo ``if TYPE_CHECKING:`` cuentan: la
  frontera es de dependencia entre módulos, como en AC-PLT-14 (que tampoco los distingue).
- **Seguimiento de #231** (``replace_transport_violations``), en todo ``apps/`` y ``config/``
  fuera de una ruta con segmento ``tests``: nadie importa ``replace_transport`` del cliente HTTP
  (con un transporte inyectado httpx ignora ``verify`` y los proxies). ``backend/tests/`` no se
  escanea.
- **AC-ENG-07** (``engine_float_violations``): la detección de C-02 de AC-PLT-31 en todo el motor,
  no solo en sus capas ``domain``/``services``/``selectors``/``api`` (el motor no las tiene).

Huecos conocidos, además de los de ``ast_rules``: un ``import *`` de un módulo que reexporta lo
prohibido, y ``replace_transport`` alcanzado por un nombre armado en tiempo de ejecución.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Sequence

from tests.architecture.allowlists import AllowEntry
from tests.architecture.ast_rules import (
    PROVIDERS,
    SourceFile,
    SourceTree,
    Violation,
    apply_allowlist,
    call_name,
    import_targets,
    iter_sources,
    literal,
    provider_of,
    resolve_relative,
)
from tests.architecture.money_rules import float_field_uses, float_uses

ENGINE = "apps.integrations.engine"
LOADING = f"{ENGINE}.loading"
HTTP = f"{ENGINE}.http"
CLIENT = f"{HTTP}.client"
HOOK = "replace_transport"
CORE_LAYERS = ("models", "services", "selectors", "api", "domain", "providers")
FORBIDDEN = (*(f"apps.integrations.{layer}" for layer in CORE_LAYERS), "django.db")

CORE = "AC-ENG-03/core"
DJANGO = "AC-ENG-03/django"
HTTPX = "AC-ENG-03/httpx"
TRANSPORT = "AC-ENG-03/transport"


def within(name: str, package: str) -> bool:
    """``name`` es ``package`` o algo debajo: ``apps.integrations.modelsx`` no es ``models``."""
    return name == package or name.startswith(f"{package}.")


def engine_sources(trees: Iterable[SourceTree]) -> Iterator[SourceFile]:
    return (source for source in iter_sources(trees) if within(source.module, ENGINE))


def star_targets(source: SourceFile) -> Iterator[tuple[int, str, bool]]:
    """``from x import *`` como ``x.*``; ``ast_rules`` solo lo informa para ``providers``."""
    for node in ast.walk(source.tree):
        if not isinstance(node, ast.ImportFrom) or all(a.name != "*" for a in node.names):
            continue
        base = node.module or ""
        if node.level:
            resolved = resolve_relative(source, node.module, node.level)
            if resolved is None:
                continue  # import_targets ya lo informa como no resuelto
            base = resolved
        if base != PROVIDERS and provider_of(base) is None:
            yield node.lineno, f"{base}.*", True


def targets(source: SourceFile) -> Iterator[tuple[int, str, bool]]:
    yield from import_targets(source)
    yield from star_targets(source)


def engine_rule(source: SourceFile, target: str, resolved: bool) -> tuple[str, str] | None:
    """(regla, mensaje) que viola ``target`` importado desde el módulo del motor ``source``."""
    if not resolved:
        return CORE, "relative import that cannot be resolved inside the tree"
    if any(within(target, forbidden) for forbidden in FORBIDDEN):
        return CORE, "the engine imports a core layer, a provider or django.db (RN-ENG-10)"
    if within(target, "django") and source.module != LOADING:
        return DJANGO, "django is imported only by engine/loading.py"
    if within(target, "httpx") and not within(source.module, HTTP):
        return HTTPX, "httpx is imported only inside engine/http/"
    return None


def engine_boundary_violations(trees: Iterable[SourceTree]) -> list[Violation]:
    """AC-ENG-03. Sin allowlist: la frontera del motor no tiene excepciones (design §3.10)."""
    violations: set[Violation] = set()
    for source in engine_sources(trees):
        for line, target, resolved in targets(source):
            if (found := engine_rule(source, target, resolved)) is not None:
                rule, msg = found
                violations.add(Violation(source.path, line, rule, target, msg))
    return sorted(violations)


def hook_name(call: ast.Call) -> bool:
    return len(call.args) > 1 and literal(call.args[1]) == HOOK


def hook_references(tree: ast.Module) -> Iterator[ast.Attribute | ast.Call]:
    """``<x>.replace_transport`` y ``getattr(<x>, "replace_transport")``, sea cual sea ``<x>``."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == HOOK:
            yield node
        if isinstance(node, ast.Call) and call_name(node) == "getattr" and hook_name(node):
            yield node


def replace_transport_violations(trees: Iterable[SourceTree]) -> list[Violation]:
    """Seguimiento de #231: el gancho de tests del cliente HTTP no sale de los tests."""
    msg = "replace_transport is a test hook: only tests may import it"
    violations: list[Violation] = []
    for source in iter_sources(trees):
        if source.module == CLIENT or "tests" in source.module.split("."):
            continue
        hits: dict[int, str] = {}
        for line, target, _ in targets(source):
            if within(target, f"{CLIENT}.{HOOK}") or target == f"{CLIENT}.*":
                hits.setdefault(line, target)
        for node in hook_references(source.tree):
            hits.setdefault(node.lineno, ast.unparse(node))
        violations += [Violation(source.path, ln, TRANSPORT, s, msg) for ln, s in hits.items()]
    return sorted(violations)


def engine_float_violations(
    trees: Iterable[SourceTree], allowlist: Sequence[AllowEntry]
) -> list[Violation]:
    """AC-ENG-07: ``float`` o ``FloatField`` en cualquier módulo del motor (C-02, RN-ENG-04).

    Recibe ``FLOAT_ALLOWLIST`` entera y usa solo las entradas del motor: las demás son de
    ``money_rules`` y acá serían entradas muertas."""
    engine_path = ENGINE.replace(".", "/") + "/"
    own = [entry for entry in allowlist if entry.path.startswith(engine_path)]
    violations: set[Violation] = set()
    for source in engine_sources(trees):
        found = [
            *(
                (node, "FloatField for money: use a DecimalField(12, 2)")
                for node in float_field_uses(source)
            ),
            *((node, "float in the engine: amounts are Decimal") for node in float_uses(source)),
        ]
        for node, msg in found:
            violations.add(Violation(source.path, node.lineno, "C-02", ast.unparse(node), msg))
    return apply_allowlist(sorted(violations), own, "C-02")
