"""HTTP layer of the engine (SPEC-03 design §3.1, ADR-0013): no other engine module uses httpx.

Adapters import from here, not from ``apps.integrations.engine``: that package stays free of
``httpx`` so the registry and ``BaseAdapter`` load without it.
"""

from apps.integrations.engine.http.client import EngineHttpClient, EngineResponse
from apps.integrations.engine.http.errors import default_4xx_error

__all__ = ["EngineHttpClient", "EngineResponse", "default_4xx_error"]
