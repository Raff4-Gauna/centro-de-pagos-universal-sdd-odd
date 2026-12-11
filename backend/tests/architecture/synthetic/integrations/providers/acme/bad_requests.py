"""AC-ENG-28 sintético: el adaptador importa requests (biblioteca de cliente HTTP).

Representa ``apps/integrations/providers/acme/bad_requests.py``. Lo parsea como AST
test_AC_ENG_28_provider_network.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

from requests import Session  # noqa: F401
