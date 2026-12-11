"""AC-ENG-03 sintético: ``loading.py`` puede importar Django, pero no ``django.db``.

Representa ``apps/integrations/engine/loading.py``. Lo parsea como AST
test_AC_ENG_03_engine_boundary.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

from django.conf import settings  # noqa: F401
from django.db import connection  # noqa: F401
