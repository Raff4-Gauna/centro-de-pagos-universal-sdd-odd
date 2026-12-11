"""AC-ENG-03 sintético: un módulo del motor que no es ``loading.py`` importa Django.

Representa ``apps/integrations/engine/bad_django.py``. Lo parsea como AST
test_AC_ENG_03_engine_boundary.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

from django.conf import settings  # noqa: F401
