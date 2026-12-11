"""AC-ENG-28 sintético: el adaptador importa httpx en vez de usar el cliente del motor.

Representa ``apps/integrations/providers/acme/bad_httpx.py``. Lo parsea como AST
test_AC_ENG_28_provider_network.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

import httpx  # noqa: F401
