"""AC-ENG-07 sintético: el motor convierte un monto a float (C-02, RN-ENG-04).

Representa ``apps/integrations/engine/bad_float.py``. Lo parsea como AST
test_AC_ENG_03_engine_boundary.py; nunca se importa (pytest ``norecursedirs``, mypy ``exclude``).
"""

from decimal import Decimal


def total(amount: Decimal) -> object:
    return float(amount)
