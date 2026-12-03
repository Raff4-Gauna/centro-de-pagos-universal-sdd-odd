"""What SPEC-04 asks of the charges module (RN-INT-24, design.md §3.7, ADR-0011).

``PendingChargesPort.has_pending_charges(ctx, integration_id) -> bool``: whether the integration
of ``ctx``'s organization has ``pending`` charges. Disconnecting asks it inside its transaction,
with the integration locked ``FOR UPDATE`` (design.md §4.5). The dependency goes from 06 to 04, so
04 cannot import the charges: SPEC-06 implements this port and registers its dotted path in
``settings.INTEGRATIONS_PENDING_CHARGES_PORT``. Until then the setting points at
``NoChargesModule``: without a charges module there are no charges.

``get_pending_charges_port()`` resolves the setting on every call (no cache, as SPEC-01's
``ports/registry.py``), so a test swaps it with ``override_settings``. If ``apps.charges`` is
installed while the setting still names ``NoChargesModule`` it raises ``ImproperlyConfigured``:
answering "no charges" there would delete the credentials of an integration with ``pending``
charges. ``checks.py`` reports the same as a system check (``integrations.E001``); this is the net
for the processes that never run checks (gunicorn, Celery).
"""

from __future__ import annotations

import uuid
from typing import Final, Protocol

from django.apps import apps
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

from apps.common.tenancy.context import TenantContext

CHARGES_APP: Final = "apps.charges"
MISSING_CHARGES_PORT: Final = (
    f"{CHARGES_APP} is installed but INTEGRATIONS_PENDING_CHARGES_PORT still names "
    "NoChargesModule: register the charges module's own PendingChargesPort (RN-INT-24)"
)


class PendingChargesPort(Protocol):
    def has_pending_charges(self, ctx: TenantContext, integration_id: uuid.UUID) -> bool: ...


class NoChargesModule:
    """The port while there is no charges module (SPEC-06): no integration has charges."""

    def has_pending_charges(self, ctx: TenantContext, integration_id: uuid.UUID) -> bool:
        return False


def _port_class() -> type:
    port_class: type = import_string(settings.INTEGRATIONS_PENDING_CHARGES_PORT)
    return port_class


def charges_port_missing() -> bool:
    """``apps.charges`` installed while the port is still ``NoChargesModule``."""
    return apps.is_installed(CHARGES_APP) and issubclass(_port_class(), NoChargesModule)


def get_pending_charges_port() -> PendingChargesPort:
    if charges_port_missing():
        raise ImproperlyConfigured(MISSING_CHARGES_PORT)
    port: PendingChargesPort = _port_class()()
    return port
