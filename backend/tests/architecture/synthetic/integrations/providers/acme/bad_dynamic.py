"""AC-ENG-28 sintético: el adaptador importa la red con un nombre literal en tiempo de ejecución.

Representa ``apps/integrations/providers/acme/bad_dynamic.py``. Lo parsea como AST
test_AC_ENG_28_provider_network.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

from importlib import import_module

import_module("requests")
__import__("socket")
