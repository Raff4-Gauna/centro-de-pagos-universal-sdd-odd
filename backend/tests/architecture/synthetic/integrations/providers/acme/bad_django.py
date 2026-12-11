"""AC-ENG-28 sintético: el adaptador ve la BD y el núcleo (RN-ENG-03).

Representa ``apps/integrations/providers/acme/bad_django.py``. Lo parsea como AST
test_AC_ENG_28_provider_network.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

from django.db import connection  # noqa: F401

from apps.integrations.models import Integration  # noqa: F401
