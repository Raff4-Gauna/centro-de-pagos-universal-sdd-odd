"""AC-ENG-03 sintético: httpx dentro de ``http/`` está permitido.

Representa ``apps/integrations/engine/http/ok_client.py``. Lo parsea como AST
test_AC_ENG_03_engine_boundary.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

import httpx  # noqa: F401
