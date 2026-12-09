"""``FakeAdapter``: a provider that moves no money and uses no network (SPEC-03 design §3.9).

For the tests of the core and for trying the integrations UI in dev, behind the flag
``INTEGRATIONS_PROVIDER_FAKE``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import ClassVar

from apps.integrations.engine import (
    BaseAdapter,
    Capability,
    ChargeMethod,
    ChargeResult,
    ConnectionResult,
    ConnectionStatus,
    ContractValueError,
    CreateChargeRequest,
    DurationRange,
    EnsurePos,
    EnsureStore,
    ErrorReason,
    FieldSchema,
    FieldSpec,
    FieldType,
    Operation,
    ProviderAuthError,
    ProviderEnvironment,
    ProviderEvent,
    ProviderNotFound,
    ProviderPos,
    ProviderRef,
    ProviderRejected,
    ProviderStatus,
    ProviderStore,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
    RefundResult,
    RefundStatus,
    WebhookVerificationError,
    provider_amount,
)
from apps.integrations.providers.fake import webhooks
from apps.integrations.providers.fake.pos import NoStoreError, OtherStoreError
from apps.integrations.providers.fake.world import (
    Body,
    ChargeAnswer,
    KeyReusedError,
    NoChargeError,
    NotRefundableError,
    OperationRecord,
    SeveralChargesError,
    world,
)

# Without a script, a token that starts like this fails the connection test: to try the UI in dev.
AUTH_INVALID_PREFIX = "fake-auth-invalid"
UNREACHABLE_PREFIX = "fake-unreachable"


class FakeAdapter(BaseAdapter):
    provider_code = "fake"
    display_name = "Proveedor de prueba"
    environments = frozenset(ProviderEnvironment)
    capabilities = frozenset(
        {
            Capability.QR_PAYMENT,
            Capability.POS_PAYMENT,
            Capability.PAYMENT_STATUS,
            Capability.CANCEL_CHARGE,
            Capability.REFUND,
            Capability.POS_MANAGEMENT,
            Capability.WEBHOOKS,
        }
    )
    supported_currencies = frozenset({"ARS"})
    charge_expiration: ClassVar[DurationRange | None] = DurationRange(
        timedelta(seconds=30), timedelta(hours=3)
    )
    webhook_max_age: ClassVar[timedelta | None] = timedelta(minutes=5)
    qr_requires_pos_ref: ClassVar[bool] = False  # only of the fake: a variant turns it on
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
        branch_link=(FieldSpec("location", FieldType.STRING, "Ubicación"),),
    )

    def _test_connection(self) -> ConnectionStatus:
        world.operations.append(OperationRecord(operation=Operation.TEST_CONNECTION))
        scripted = world.next_outcome(Operation.TEST_CONNECTION)
        if isinstance(scripted, ConnectionStatus):
            return scripted
        token = self._token()
        if token.startswith(AUTH_INVALID_PREFIX):
            raise ProviderAuthError(provider_code=self.provider_code)
        if token.startswith(UNREACHABLE_PREFIX):
            raise ProviderUnavailable(provider_code=self.provider_code, reason=ErrorReason.TIMEOUT)
        return ConnectionStatus(ConnectionResult.CONNECTED, account_id=account_of(token))

    def _create_charge(self, request: CreateChargeRequest) -> ChargeResult:
        needs_pos = request.method is ChargeMethod.QR and type(self).qr_requires_pos_ref
        if needs_pos and request.pos_ref is None:  # before reaching the provider (AC-ENG-34)
            raise self._invalid(ErrorReason.POS_REF_REQUIRED)
        order = {
            "method": request.method.value,
            "total": str(request.amount),
            "currency": request.currency,
            "reference": request.external_reference,
            "pos": "" if request.pos_ref is None else request.pos_ref.value,
            "description": request.description or "",
        }
        key = self.provider_idempotency_value(request.idempotency_key)
        try:
            answer = world.create_charge(account_of(self._token()), key, order, request.expires_in)
        except KeyReusedError:
            raise self._invalid(ErrorReason.IDEMPOTENCY_CONFLICT) from None
        return _charge_result(answer)

    def _get_charge(self, ref: ProviderRef) -> ChargeResult:
        account = account_of(self._token())
        answer = world.read_charge(Operation.GET_CHARGE, account, "id", ref.value)
        if answer is None:
            raise ProviderNotFound(provider_code=self.provider_code)
        return _charge_result(answer)

    def _find_charge(self, external_reference: str) -> ChargeResult | None:
        account = account_of(self._token())
        find = Operation.FIND_CHARGE
        try:
            answer = world.read_charge(find, account, "reference", external_reference)
        except SeveralChargesError:
            reason = ErrorReason.EXISTENCE_AMBIGUOUS
            raise ProviderUnknown(provider_code=self.provider_code, reason=reason) from None
        return None if answer is None else _charge_result(answer)

    def _cancel_charge(self, ref: ProviderRef, idempotency_key: str) -> ChargeResult:
        key = self.provider_idempotency_value(idempotency_key)
        try:
            return _charge_result(world.cancel_charge(account_of(self._token()), key, ref.value))
        except NoChargeError:
            raise ProviderNotFound(provider_code=self.provider_code) from None
        except KeyReusedError:
            raise self._invalid(ErrorReason.IDEMPOTENCY_CONFLICT) from None

    def _refund(self, ref: ProviderRef, amount: Decimal, idempotency_key: str) -> RefundResult:
        key = self.provider_idempotency_value(idempotency_key)
        try:
            return _refund_result(world.refund(account_of(self._token()), key, ref.value, amount))
        except NoChargeError:
            raise ProviderNotFound(provider_code=self.provider_code) from None
        except NotRefundableError:
            raise ProviderRejected(provider_code=self.provider_code) from None
        except KeyReusedError:
            raise self._invalid(ErrorReason.IDEMPOTENCY_CONFLICT) from None

    def _list_stores(self) -> tuple[ProviderStore, ...]:
        return world.pos.list_stores(account_of(self._token()))

    def _list_pos(self, store_ref: ProviderRef | None) -> tuple[ProviderPos, ...]:
        return world.pos.list_pos(account_of(self._token()), store_ref)

    def _ensure_store(self, request: EnsureStore) -> ProviderRef:
        account = account_of(self._token())
        return world.pos.ensure_store(account, request.external_key, request.name)

    def _ensure_pos(self, request: EnsurePos) -> ProviderRef:
        account, key = account_of(self._token()), request.external_key
        try:
            return world.pos.ensure_pos(account, key, request.store_ref, request.name)
        except OtherStoreError:
            raise self._invalid(ErrorReason.POS_STORE_MISMATCH) from None
        except NoStoreError:
            raise ProviderNotFound(provider_code=self.provider_code) from None

    def _verify_webhook(
        self, headers: Mapping[str, str], query: Mapping[str, str], raw_body: bytes, now: datetime
    ) -> None:
        credentials = self.context.credentials
        secret = (
            credentials.get("webhook_secret") if "webhook_secret" in credentials.names() else None
        )
        # The registry requires it with ``WEBHOOKS``; without it, every notice would be too old.
        max_age = type(self).webhook_max_age or timedelta(0)
        reason = webhooks.problem(secret, headers, raw_body, now, max_age)
        if reason is not None:
            raise WebhookVerificationError(provider_code=self.provider_code, reason=reason)

    def _parse_webhook(self, raw_body: bytes) -> ProviderEvent:
        event = webhooks.parse(raw_body)
        if event is None:  # raised outside ``except``: no context that keeps the body
            raise self._invalid(ErrorReason.WEBHOOK_UNPARSEABLE)
        return event

    def _token(self) -> str:
        return self.context.credentials.get("api_token")

    def _invalid(self, reason: ErrorReason) -> ProviderValidationError:
        return ProviderValidationError(provider_code=self.provider_code, reason=reason)


def account_of(token: str) -> str:
    """The account a token belongs to: always the same one, and it doesn't reveal the token."""
    return f"fake-acct-{hashlib.sha256(token.encode()).hexdigest()[:12]}"


def _charge_result(answer: ChargeAnswer) -> ChargeResult:
    """Only what the contract has: the rest of the body stays here (RN-ENG-18)."""
    body = answer.charge
    known = body["state"] in set(ProviderStatus)
    return ChargeResult(
        provider_ref=ProviderRef(body["id"]),
        external_reference=body["reference"],
        status=ProviderStatus(body["state"]) if known else ProviderStatus.UNKNOWN,
        amount=_amount(body["total"]),
        currency=body["currency"],
        expires_at=_expiration(body["expires"]),
        refunds=tuple(_refund_result(refund) for refund in answer.refunds),
        qr_data=body["qr"] or None,
    )


def _refund_result(body: Body) -> RefundResult:
    known = body["state"] in set(RefundStatus)
    return RefundResult(
        refund_ref=ProviderRef(body["id"]),
        amount=_amount(body["total"]),
        status=RefundStatus(body["state"]) if known else RefundStatus.UNKNOWN,
    )


# What can't be read is an invalid answer of the provider, not a bug of the adapter (Q-327).


def _amount(text: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ContractValueError("amount: not a number") from None
    return provider_amount(value)


def _expiration(text: str) -> datetime:
    try:
        value = datetime.fromisoformat(text)
        # Without a zone it can't be converted: the DTO rejects it.
        return value if value.tzinfo is None else value.astimezone(UTC)
    except (ValueError, OverflowError):  # in UTC it may be out of the range of ``datetime``
        raise ContractValueError("expires_at: not a date") from None
