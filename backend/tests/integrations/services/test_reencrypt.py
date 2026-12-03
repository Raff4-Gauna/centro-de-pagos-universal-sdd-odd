"""Re-encrypt the stored credential sets with the active key (``services/reencrypt.py``; T-INT-14).

AC-INT-44 on the real database (ADR-0003 §5.3, §6): with ``K1`` and ``K2`` in the keyring and
``K2`` active, every set of A and B ends with ``K2``, the decrypted content and
``credentials_updated_at`` do not change, one ``integration.credentials_reencrypted`` per
organization carries counts and key ids only, a set that does not decrypt is not written and is
counted, a set already on the active key is skipped under its lock, and once ``K1`` leaves the
keyring everything still opens. The keys and values are synthetic (C-06).
"""

from __future__ import annotations

import base64
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any

import pytest
import structlog
from django.db import OperationalError, connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from pydantic import SecretStr
from structlog.testing import capture_logs

from apps.common.audit.port import AuditActorKind, get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.common.tenancy.current import current_tenant, tenant_scope
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.credential_cipher import Sealed, open_sealed, seal
from apps.integrations.keyring import get_keyring
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.services import reencrypt
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.integrations.services.reencrypt import pending_by_key, reencrypt_credentials
from apps.tenancy.models import Organization
from apps.tenancy.services.platform_org import Operator
from tests.tenancy.locking import PLATFORM, add_member, new_org, system_ctx

pytestmark = pytest.mark.django_db

K1 = bytes(range(32, 64))
K2 = bytes(range(64, 96))
OPERATOR = Operator(email="operator@hub.test", os_user="ops")
REENCRYPTED = IntegrationsAuditAction.INTEGRATION_CREDENTIALS_REENCRYPTED
UPDATED_AT = timezone.now().replace(microsecond=0) - timedelta(days=3)


def _text(key: bytes) -> str:
    return base64.urlsafe_b64encode(key).decode().rstrip("=")


def use_keyring(settings: Any, active: str, **keys: bytes) -> None:
    settings.INTEGRATIONS_CREDENTIAL_KEYS = SecretStr(
        ",".join(f"{key_id}:{_text(key)}" for key_id, key in keys.items())
    )
    settings.INTEGRATIONS_CREDENTIAL_ACTIVE_KEY = SecretStr(active)


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """As ``tests/integrations/api/test_webhook_key_regenerate.py``: no logger cached here."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def recorded() -> Iterator[RecordingSink]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield sink
    sink.clear()


def secrets_of(name: str) -> dict[str, str]:
    return {"access_token": f"fake-secret-{name}", "webhook_secret": f"fake-hook-{name}"}


def new_set(organization: Organization, name: str) -> CredentialSet:
    """An integration of ``organization`` with its set sealed by the keyring active now."""
    member = add_member(organization, f"owner-{uuid.uuid4().hex[:8]}", Role.OWNER)
    ctx = system_ctx(organization.id)
    with tenant_scope(ctx), transaction.atomic():
        integration = Integration.objects.for_tenant(ctx).create(
            provider_code="fake", name=name, environment="test", created_by_id=member.user_id
        )
        sealed = seal(get_keyring(), organization.id, integration.id, secrets_of(name))
        return CredentialSet.objects.for_tenant(ctx).create(
            integration=integration,
            version=1,
            key_id=sealed.key_id,
            format_version=sealed.format_version,
            ciphertext=sealed.blob,
            secret_field_names=sorted(secrets_of(name)),
            credentials_updated_at=UPDATED_AT,
            updated_by_id=member.user_id,
        )


def stored(credential_set: CredentialSet) -> CredentialSet:
    return CredentialSet.objects.unscoped(PLATFORM).get(pk=credential_set.pk)


def opened(credential_set: CredentialSet) -> dict[str, str]:
    row = stored(credential_set)
    sealed = Sealed(
        key_id=row.key_id, format_version=row.format_version, blob=bytes(row.ciphertext)
    )
    return open_sealed(get_keyring(), row.organization_id, row.integration_id, sealed)


@pytest.fixture
def rotated(settings: Any) -> dict[str, list[CredentialSet]]:
    """Two sets of A and one of B sealed with ``K1``; then ``K2`` is added as the active key."""
    use_keyring(settings, "k1", k1=K1)
    org_a, org_b = new_org("A"), new_org("B")
    sets = {"A": [new_set(org_a, "a1"), new_set(org_a, "a2")], "B": [new_set(org_b, "b1")]}
    use_keyring(settings, "k2", k1=K1, k2=K2)
    return sets


def events_of(sink: RecordingSink, *organizations: uuid.UUID) -> list[Any]:
    return [
        event
        for event in sink.events
        if event.action == REENCRYPTED and event.organization_id in organizations
    ]


def test_AC_INT_44_reencrypt_moves_all_sets_to_active_key(
    rotated: dict[str, list[CredentialSet]], recorded: RecordingSink
) -> None:
    every = rotated["A"] + rotated["B"]
    # Before the run both keys are still read: each row names its own key (ADR-0003 §5.2).
    assert [opened(each) for each in every] == [secrets_of(n) for n in ("a1", "a2", "b1")]
    assert pending_by_key() == {"k1": 3}

    result = reencrypt_credentials(OPERATOR, batch_size=1)

    assert {stored(each).key_id for each in every} == {"k2"}
    assert all(stored(each).reencrypted_at is not None for each in every)
    assert (result.reencrypted, result.skipped, result.failed) == (3, 0, 0)
    assert result.from_key_ids == ("k1",)
    assert result.to_key_id == "k2"
    assert pending_by_key() == {}
    # Idempotent: a second run finds nothing left to do.
    again = reencrypt_credentials(OPERATOR)
    assert (again.reencrypted, again.skipped, again.failed) == (0, 0, 0)


def test_AC_INT_44_content_and_updated_at_unchanged(
    rotated: dict[str, list[CredentialSet]],
) -> None:
    before = {each.pk: bytes(stored(each).ciphertext) for each in rotated["A"] + rotated["B"]}

    reencrypt_credentials(OPERATOR)

    for name, each in zip(("a1", "a2", "b1"), rotated["A"] + rotated["B"], strict=True):
        row = stored(each)
        assert opened(each) == secrets_of(name)
        assert row.credentials_updated_at == UPDATED_AT
        assert row.version == 1
        # A fresh nonce: the blob is new, not the old one relabeled (ADR-0003 §1).
        assert bytes(row.ciphertext)[:12] != before[each.pk][:12]


def test_AC_INT_44_one_event_per_organization_without_values(
    rotated: dict[str, list[CredentialSet]], recorded: RecordingSink
) -> None:
    org_a, org_b = rotated["A"][0].organization_id, rotated["B"][0].organization_id
    with capture_logs() as logs:
        reencrypt_credentials(OPERATOR, batch_size=1)

    events = events_of(recorded, org_a, org_b)
    assert sorted((e.organization_id, e.metadata["count"]) for e in events) == sorted(
        [(org_a, 2), (org_b, 1)]
    )
    for event in events:
        assert event.actor.kind == AuditActorKind.PLATFORM_OPERATOR
        assert event.actor.name == OPERATOR.email
        assert event.metadata == {
            "count": event.metadata["count"],
            "from_key_ids": ["k1"],
            "to_key_id": "k2",
            "os_user": "ops",
        }
    assert REENCRYPTED in AUDIT_TRIGGERS
    assert AUDIT_TRIGGERS[REENCRYPTED] is reencrypt_credentials
    batches = [log for log in logs if log["event"] == "integrations.reencrypt_batch"]
    assert sum(log["rows"] for log in batches) == 3
    assert {log["to_key_id"] for log in batches} == {"k2"}
    assert all(set(log) >= {"skipped", "failed", "from_key_ids", "duration_ms"} for log in batches)
    # Nothing of a set nor of a key in any event or log (C-06, ADR-0003 §6).
    text = repr(events) + repr(logs) + repr(reencrypt_credentials(OPERATOR))
    for name in ("a1", "a2", "b1"):
        for value in secrets_of(name).values():
            assert value not in text
    for key in (K1, K2):
        assert _text(key) not in text
        assert key.hex() not in text


def test_AC_INT_44_undecryptable_set_is_skipped_and_counted(
    rotated: dict[str, list[CredentialSet]], recorded: RecordingSink
) -> None:
    broken, healthy = rotated["A"]
    # Its blob moved to another row: the additional data no longer matches (bad tag).
    CredentialSet.objects.unscoped(PLATFORM).filter(pk=broken.pk).update(
        ciphertext=bytes(stored(healthy).ciphertext)
    )
    blob = bytes(stored(broken).ciphertext)

    with capture_logs() as logs:
        result = reencrypt_credentials(OPERATOR)

    assert (result.reencrypted, result.failed) == (2, 1)
    row = stored(broken)
    assert (row.key_id, bytes(row.ciphertext), row.reencrypted_at) == ("k1", blob, None)
    assert stored(healthy).key_id == "k2"
    failures = [log for log in logs if log["event"] == "integrations.reencrypt_failed"]
    assert failures == [
        {
            "event": "integrations.reencrypt_failed",
            "log_level": "warning",
            "integration_id": str(broken.integration_id),
            "cipher_key_id": "k1",
        }
    ]
    # The failed set is not in its organization's count.
    [event] = events_of(recorded, broken.organization_id)
    assert event.metadata["count"] == 1
    assert pending_by_key() == {"k1": 1}


def test_AC_INT_44_missing_key_set_is_counted_as_failed(
    rotated: dict[str, list[CredentialSet]], settings: Any, recorded: RecordingSink
) -> None:
    use_keyring(settings, "k2", k2=K2)  # k1 removed too early: those sets cannot be read

    result = reencrypt_credentials(OPERATOR)

    assert (result.reencrypted, result.failed) == (0, 3)
    assert {stored(each).key_id for each in rotated["A"] + rotated["B"]} == {"k1"}
    assert (
        events_of(recorded, *(each.organization_id for each in rotated["A"] + rotated["B"])) == []
    )


def test_AC_INT_44_already_active_set_is_skipped_under_lock(
    rotated: dict[str, list[CredentialSet]],
    monkeypatch: pytest.MonkeyPatch,
    recorded: RecordingSink,
) -> None:
    [target] = rotated["B"]
    # Listed with k1, but re-encrypted by another run (or replaced) before its lock is taken.
    real_pending_ids = reencrypt._pending_ids

    def listed_then_raced(ctx: Any, active_id: str, after: Any, limit: int) -> list[uuid.UUID]:
        ids = real_pending_ids(ctx, active_id, after, limit)
        if target.pk in ids:
            CredentialSet.objects.unscoped(PLATFORM).filter(pk=target.pk).update(key_id="k2")
        return ids

    monkeypatch.setattr(reencrypt, "_pending_ids", listed_then_raced)
    blob = bytes(stored(target).ciphertext)

    with CaptureQueriesContext(connection) as queries:
        result = reencrypt_credentials(OPERATOR)

    assert (result.reencrypted, result.skipped, result.failed) == (2, 1, 0)
    row = stored(target)
    assert (bytes(row.ciphertext), row.reencrypted_at) == (blob, None)
    sql = [query["sql"] for query in queries.captured_queries if target.pk.hex in query["sql"]]
    assert any("FOR UPDATE" in each for each in sql)
    # The only UPDATE of the row is the race's own (key_id): the service wrote nothing.
    assert not any(each.startswith("UPDATE") and "reencrypted_at" in each for each in sql)
    # B re-encrypted nothing in this run: no event for it, and the skipped set is not counted.
    assert events_of(recorded, target.organization_id) == []


def test_AC_INT_44_sets_readable_after_removing_old_key(
    rotated: dict[str, list[CredentialSet]], settings: Any
) -> None:
    reencrypt_credentials(OPERATOR)

    use_keyring(settings, "k2", k2=K2)

    names = ("a1", "a2", "b1")
    assert [opened(each) for each in rotated["A"] + rotated["B"]] == [secrets_of(n) for n in names]
    assert pending_by_key() == {}


def test_reencrypt_batch_size_must_be_positive() -> None:
    with pytest.raises(ValueError, match="batch_size"):
        reencrypt_credentials(OPERATOR, batch_size=0)


def test_AC_INT_44_interrupted_run_audits_committed_sets(
    rotated: dict[str, list[CredentialSet]],
    monkeypatch: pytest.MonkeyPatch,
    recorded: RecordingSink,
) -> None:
    org_a = rotated["A"][0].organization_id
    first, second = sorted(rotated["A"], key=lambda each: each.pk)
    real_lock_wait = reencrypt.bounded_lock_wait
    locks_of_a: list[None] = []

    @contextmanager
    def lock_times_out_on_second_set_of_a() -> Iterator[None]:
        ctx = current_tenant()
        if ctx is not None and ctx.organization_id == org_a:
            locks_of_a.append(None)
            if len(locks_of_a) == 2:
                raise OperationalError("canceling statement due to lock timeout")
        with real_lock_wait():
            yield

    monkeypatch.setattr(reencrypt, "bounded_lock_wait", lock_times_out_on_second_set_of_a)

    with pytest.raises(OperationalError, match="lock timeout"):
        reencrypt_credentials(OPERATOR)

    assert (stored(first).key_id, stored(second).key_id) == ("k2", "k1")
    [event] = events_of(recorded, org_a)
    assert event.metadata == {
        "count": 1,
        "from_key_ids": ["k1"],
        "to_key_id": "k2",
        "os_user": "ops",
    }
    assert event.actor.name == OPERATOR.email


def test_AC_INT_44_interrupted_run_keeps_the_error_if_its_event_fails(
    rotated: dict[str, list[CredentialSet]], monkeypatch: pytest.MonkeyPatch
) -> None:
    org_a = rotated["A"][0].organization_id
    real_one, real_record = reencrypt._reencrypt_one, reencrypt.record_event
    sets_of_a: list[None] = []

    def second_of_a_is_interrupted(ctx: Any, *args: Any) -> Any:
        if ctx.organization_id == org_a:
            sets_of_a.append(None)
            if len(sets_of_a) == 2:
                raise KeyboardInterrupt
        return real_one(ctx, *args)

    def audit_of_a_down(*args: Any, **kwargs: Any) -> Any:
        if kwargs["ctx"].organization_id == org_a:
            raise RuntimeError("audit sink down")
        return real_record(*args, **kwargs)

    monkeypatch.setattr(reencrypt, "_reencrypt_one", second_of_a_is_interrupted)
    monkeypatch.setattr(reencrypt, "record_event", audit_of_a_down)

    # The interrupt, not the audit failure, is what the operator sees.
    with capture_logs() as logs, pytest.raises(KeyboardInterrupt):
        reencrypt_credentials(OPERATOR)

    errors = [log for log in logs if log["log_level"] == "error"]
    assert [(log["event"], log["rows"]) for log in errors] == [
        ("integrations.reencrypt_audit_failed", 1)
    ]


def test_AC_INT_44_suspended_organization_is_reencrypted(
    settings: Any, recorded: RecordingSink
) -> None:
    use_keyring(settings, "k1", k1=K1)
    suspended = new_org("S", OrgStatus.SUSPENDED)
    credential_set = new_set(suspended, "s1")
    use_keyring(settings, "k2", k1=K1, k2=K2)

    reencrypt_credentials(OPERATOR)

    assert stored(credential_set).key_id == "k2"
    assert opened(credential_set) == secrets_of("s1")
    [event] = events_of(recorded, suspended.id)
    assert event.metadata["count"] == 1
