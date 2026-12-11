"""AC-ENG-03 sintético: un módulo del motor fuera de ``http/`` importa httpx.

Representa ``apps/integrations/engine/bad_httpx.py``. Lo parsea como AST
test_AC_ENG_03_engine_boundary.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

import httpx  # noqa: F401
