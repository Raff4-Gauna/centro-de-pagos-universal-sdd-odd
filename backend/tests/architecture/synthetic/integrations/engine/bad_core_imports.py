"""AC-ENG-03 sintético: el motor importa capas del núcleo, ``django.db`` y un proveedor (C-09).

Representa ``apps/integrations/engine/bad_core_imports.py``. Lo parsea como AST
test_AC_ENG_03_engine_boundary.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

import importlib

from django.db import transaction  # noqa: F401

from apps.integrations import models  # noqa: F401
from apps.integrations.providers.fake import FakeAdapter  # noqa: F401

from .. import selectors  # noqa: F401
from ..providers import fake  # noqa: F401

importlib.import_module("apps.integrations.services")
