"""AC-ENG-03 sintético: código de producción importa el gancho de tests del cliente HTTP.

Representa ``apps/integrations/engine/bad_transport_hook.py``. Lo parsea como AST
test_AC_ENG_03_engine_boundary.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

from .http.client import replace_transport  # noqa: F401
