"""AC-ENG-28 sintético: el adaptador abre la red con la stdlib (socket, http, urllib).

Representa ``apps/integrations/providers/acme/bad_socket.py``. Lo parsea como AST
test_AC_ENG_28_provider_network.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

import socket  # noqa: F401
from http.client import HTTPSConnection  # noqa: F401
from urllib.request import urlopen  # noqa: F401
