"""The permission matrix of SPEC-04 as code (spec §4, RN-INT-08, RN-INT-25, design.md §3.5).

Pure: no Django. The same mechanism as SPEC-02 (``apps.common.authz``): each action is an
``ActionSpec`` and ``require()`` decides. ``INTEGRATIONS_ACTIONS`` is the only source of
permissions of this module: an action that is not here cannot be done (deny by default). It is
read-only.

- Every action is for ``owner`` and ``admin``; ``operator`` and ``viewer`` only read the summary of
  an integration, its capabilities, the registers and the links (Q-404, Q-412).
- ``api_key_scope`` is ``None`` everywhere until SPEC-11 decides the ERP column (Q-420): an API key
  is denied every action.
- Testing the connection and disconnecting are ``WRITE``, not ``REDUCE_ACCESS``: a ``suspended``
  organization is refused both (Q-417 a), AC-INT-17).

The tests transcribe the table of ``spec.sdd.md`` §4 and compare it with ``require()``
(``tests/integrations/domain/test_permission_matrix.py``): a change here without a change in the
spec, or the other way round, fails (C-12).
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from apps.common.authz.actions import ActionKind, ActionSpec
from apps.common.authz.roles import Role


class IntegrationsAction(StrEnum):
    PROVIDER_LIST = "integration_provider.list"
    INTEGRATION_READ = "integration.read"
    INTEGRATION_READ_DETAIL = "integration.read_detail"
    INTEGRATION_CAPABILITIES = "integration.capabilities"
    INTEGRATION_CREATE = "integration.create"
    INTEGRATION_UPDATE = "integration.update"
    INTEGRATION_REPLACE_CREDENTIALS = "integration.replace_credentials"
    INTEGRATION_TEST_CONNECTION = "integration.test_connection"
    INTEGRATION_DEACTIVATE = "integration.deactivate"
    INTEGRATION_REACTIVATE = "integration.reactivate"
    INTEGRATION_DISCONNECT = "integration.disconnect"
    INTEGRATION_REGENERATE_WEBHOOK_KEY = "integration.regenerate_webhook_key"
    INTEGRATION_PROVIDER_LOOKUP = "integration.provider_lookup"
    BRANCH_LINK_READ = "branch_link.read"
    BRANCH_LINK_CREATE = "branch_link.create"
    BRANCH_LINK_DEACTIVATE = "branch_link.deactivate"
    BRANCH_LINK_REACTIVATE = "branch_link.reactivate"
    CASH_REGISTER_READ = "cash_register.read"
    CASH_REGISTER_CREATE = "cash_register.create"
    CASH_REGISTER_UPDATE = "cash_register.update"
    CASH_REGISTER_DEACTIVATE = "cash_register.deactivate"
    CASH_REGISTER_REACTIVATE = "cash_register.reactivate"


_EVERY_ROLE = frozenset(Role)
_MANAGERS = frozenset({Role.OWNER, Role.ADMIN})

_READ, _WRITE = ActionKind.READ, ActionKind.WRITE
_A = IntegrationsAction

_MATRIX: dict[IntegrationsAction, tuple[frozenset[Role], ActionKind]] = {
    _A.PROVIDER_LIST: (_MANAGERS, _READ),
    _A.INTEGRATION_READ: (_EVERY_ROLE, _READ),
    _A.INTEGRATION_READ_DETAIL: (_MANAGERS, _READ),
    _A.INTEGRATION_CAPABILITIES: (_EVERY_ROLE, _READ),
    _A.INTEGRATION_CREATE: (_MANAGERS, _WRITE),
    _A.INTEGRATION_UPDATE: (_MANAGERS, _WRITE),
    _A.INTEGRATION_REPLACE_CREDENTIALS: (_MANAGERS, _WRITE),
    _A.INTEGRATION_TEST_CONNECTION: (_MANAGERS, _WRITE),  # Q-417 a)
    _A.INTEGRATION_DEACTIVATE: (_MANAGERS, _WRITE),
    _A.INTEGRATION_REACTIVATE: (_MANAGERS, _WRITE),
    _A.INTEGRATION_DISCONNECT: (_MANAGERS, _WRITE),  # AC-INT-17: refused when suspended
    _A.INTEGRATION_REGENERATE_WEBHOOK_KEY: (_MANAGERS, _WRITE),
    _A.INTEGRATION_PROVIDER_LOOKUP: (_MANAGERS, _READ),
    _A.BRANCH_LINK_READ: (_EVERY_ROLE, _READ),
    _A.BRANCH_LINK_CREATE: (_MANAGERS, _WRITE),
    _A.BRANCH_LINK_DEACTIVATE: (_MANAGERS, _WRITE),
    _A.BRANCH_LINK_REACTIVATE: (_MANAGERS, _WRITE),
    _A.CASH_REGISTER_READ: (_EVERY_ROLE, _READ),
    _A.CASH_REGISTER_CREATE: (_MANAGERS, _WRITE),
    _A.CASH_REGISTER_UPDATE: (_MANAGERS, _WRITE),
    _A.CASH_REGISTER_DEACTIVATE: (_MANAGERS, _WRITE),
    _A.CASH_REGISTER_REACTIVATE: (_MANAGERS, _WRITE),
}

INTEGRATIONS_ACTIONS: Mapping[IntegrationsAction, ActionSpec] = MappingProxyType(
    {
        # api_key_scope=None until SPEC-11 (Q-420): no API key passes any of them.
        action: ActionSpec(name=action.value, roles=roles, kind=kind, api_key_scope=None)
        for action, (roles, kind) in _MATRIX.items()
    }
)

# The ones no representation of this module can bring, because there is no resource yet: showing the
# section (Q-434 a)) and creating (Q-447 a)). The active organization's detail brings them in its
# ``allowed_actions`` (``settings.TENANCY_ORGANIZATION_ACTIONS``), in the order of the matrix.
ORGANIZATION_ACTIONS: tuple[ActionSpec, ...] = tuple(
    INTEGRATIONS_ACTIONS[action]
    for action in (
        _A.PROVIDER_LIST,
        _A.INTEGRATION_CREATE,
        _A.BRANCH_LINK_CREATE,
        _A.CASH_REGISTER_CREATE,
    )
)
