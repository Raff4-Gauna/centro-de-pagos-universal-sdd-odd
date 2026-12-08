"""``FakeAdapter``: a provider that moves no money and uses no network (SPEC-03 design §3.9).

For the tests of the core and for trying the integrations UI in dev, behind the flag
``INTEGRATIONS_PROVIDER_FAKE``. Each capability arrives with its hooks (T-ENG-19 to T-ENG-22).
"""

from __future__ import annotations

import hashlib
from decimal import Decimal

from apps.integrations.engine import (
    BaseAdapter,
    ConnectionResult,
    ConnectionStatus,
    ErrorReason,
    FieldSchema,
    FieldSpec,
    FieldType,
    Operation,
    ProviderAuthError,
    ProviderEnvironment,
    ProviderUnavailable,
)
from apps.integrations.providers.fake.world import OperationRecord, world

# Without a script, a token that starts like this fails the connection test: to try the UI in dev.
AUTH_INVALID_PREFIX = "fake-auth-invalid"
UNREACHABLE_PREFIX = "fake-unreachable"


class FakeAdapter(BaseAdapter):
    provider_code = "fake"
    display_name = "Proveedor de prueba"
    environments = frozenset(ProviderEnvironment)
    capabilities = frozenset()
    field_schema = FieldSchema(
        credentials=(
            FieldSpec(
                "api_token",
                FieldType.STRING,
                "Token de acceso",
                secret=True,
                help_text="Empieza con fake- y sigue con 4 a 64 letras, números o guiones.",
                pattern=r"fake-[A-Za-z0-9-]{4,64}",
            ),
            FieldSpec(
                "webhook_secret", FieldType.STRING, "Clave de avisos", required=False, secret=True
            ),
        ),
        configuration=(
            FieldSpec(
                "statement_label",
                FieldType.STRING,
                "Texto del resumen",
                required=False,
                max_length=22,
            ),
            FieldSpec(
                "max_items",
                FieldType.INTEGER,
                "Máximo de ítems",
                required=False,
                min_value=1,
                max_value=100,
            ),
            FieldSpec(
                "amount_hint",
                FieldType.DECIMAL,
                "Monto sugerido",
                required=False,
                min_value=Decimal(0),
                max_value=Decimal(100),
                decimal_places=2,
            ),
        ),
    )

    def _test_connection(self) -> ConnectionStatus:
        world.operations.append(OperationRecord(operation=Operation.TEST_CONNECTION))
        scripted = world.next_outcome(Operation.TEST_CONNECTION)
        if scripted is not None:
            return scripted
        token = self.context.credentials.get("api_token")
        if token.startswith(AUTH_INVALID_PREFIX):
            raise ProviderAuthError(provider_code=self.provider_code)
        if token.startswith(UNREACHABLE_PREFIX):
            raise ProviderUnavailable(provider_code=self.provider_code, reason=ErrorReason.TIMEOUT)
        return ConnectionStatus(ConnectionResult.CONNECTED, account_id=account_of(token))


def account_of(token: str) -> str:
    """The account a token belongs to: always the same one, and it doesn't reveal the token."""
    return f"fake-acct-{hashlib.sha256(token.encode()).hexdigest()[:12]}"
