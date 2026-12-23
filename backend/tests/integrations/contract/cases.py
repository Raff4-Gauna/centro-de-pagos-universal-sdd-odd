"""The contract cases: the same for every adapter, through its harness (SPEC-03 design §9).

Each case names the capability it needs; ``test_contract.py`` skips it, with the reason, for an
adapter that doesn't declare it (spec §12). None of them depends on how a provider works.
"""

from __future__ import annotations

import logging
from dataclasses import fields, is_dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from structlog.testing import capture_logs

from apps.integrations import engine
from apps.integrations.domain.field_data import FieldDataOutdated, current_section
from apps.integrations.engine import (
    BaseAdapter,
    Capability,
    EnsurePos,
    EnsureStore,
    FieldSection,
    ProviderRegistry,
)
from tests.integrations.contract.harnesses import SENT, Harness
from tests.integrations.engine.stubs import KEY

OTHER_KEY = str(UUID(int=0xDEF))
# What a DTO about an event must not carry: it says what to look up (RN-ENG-17).
STATE_FIELDS = frozenset({"state", "status"})


def schema_is_declared(adapter_class: type[BaseAdapter]) -> None:
    """AC-ENG-09: a ``FieldSchema`` (``BaseAdapter`` only annotates it) a new registry accepts."""
    assert isinstance(getattr(adapter_class, "field_schema", None), engine.FieldSchema)
    ProviderRegistry().register(adapter_class)  # raises with the first invalid declaration


def needs(harness: Harness, capability: Capability) -> None:
    """Skip, saying why, a case the adapter can't have (spec §12): never a silent pass."""
    if capability not in harness.adapter_class.capabilities:
        pytest.skip(f"{harness.adapter_class.provider_code} does not declare {capability.value}")


def connection_is_a_read(harness: Harness) -> None:
    """AC-ENG-11: twice the same answer, and nothing written."""
    first = harness.adapter().test_connection()
    assert harness.adapter().test_connection() == first
    assert harness.writes() == ()


def idempotency_value_is_deterministic(harness: Harness) -> None:
    """AC-ENG-31: the same key gives the same value, also from another instance (a retry)."""
    adapter_class = harness.adapter_class
    value = adapter_class.provider_idempotency_value(KEY)
    assert isinstance(value, str)
    assert value
    assert type(harness.adapter()).provider_idempotency_value(KEY) == value
    assert adapter_class.provider_idempotency_value(OTHER_KEY) != value


def list_stores_is_a_read(harness: Harness) -> None:
    """AC-ENG-12: the Stores with reference and name, and nothing written."""
    needs(harness, Capability.POS_MANAGEMENT)
    ref = harness.adapter().ensure_store(EnsureStore("k1", "A", harness.store_data()))
    before = harness.writes()
    stores = harness.adapter().list_stores()
    assert harness.adapter().list_stores() == stores
    assert engine.ProviderStore(ref, "A") in stores
    assert harness.writes() == before


def ensure_store_reuses_existing(harness: Harness) -> None:
    """AC-ENG-13, RN-ENG-12: an existing ``external_key`` gives its ref back, unchanged and with
    no write; a Store and a POS."""
    needs(harness, Capability.POS_MANAGEMENT)
    ref = harness.adapter().ensure_store(EnsureStore("k1", "A", harness.store_data()))
    pos = harness.adapter().ensure_pos(EnsurePos("p1", ref, "Caja 1"))
    before = harness.writes()
    assert harness.adapter().ensure_store(EnsureStore("k1", "B", harness.store_data())) == ref
    assert harness.adapter().ensure_pos(EnsurePos("p1", ref, "Caja 2")) == pos
    assert harness.writes() == before
    names = {store.name for store in harness.adapter().list_stores() if store.ref == ref}
    assert names == {"A"}
    assert {each.name for each in harness.adapter().list_pos() if each.ref == pos} == {"Caja 1"}


def altered_notice_is_rejected(harness: Harness) -> None:
    """AC-ENG-22: a changed byte or an old notice is not authentic; a resent one, the same key."""
    needs(harness, Capability.WEBHOOKS)
    adapter = harness.adapter()
    headers, body = harness.signed_notice(SENT)
    assert adapter.verify_webhook(headers, {}, body, SENT) is None
    for position in (0, len(body) // 2, len(body) - 1):
        altered = bytearray(body)
        altered[position] ^= 1
        with pytest.raises(engine.WebhookVerificationError):
            adapter.verify_webhook(headers, {}, bytes(altered), SENT)
    max_age = harness.adapter_class.webhook_max_age
    assert max_age is not None
    with pytest.raises(engine.WebhookVerificationError):
        adapter.verify_webhook(headers, {}, body, SENT + max_age + timedelta(seconds=1))
    first, again = adapter.parse_webhook(body), harness.adapter().parse_webhook(body)
    assert first.dedup_key == again.dedup_key
    assert not {field.name for field in fields(first)} & STATE_FIELDS
    assert harness.writes() == ()


def raw_marker_is_absent(harness: Harness) -> None:
    """AC-ENG-23: no field nor ``repr`` of a result has the raw answer."""
    results = harness.results()
    assert results
    raw = harness.raw_answers()
    assert raw  # the answers had the marker: otherwise the case proves nothing
    for answer in raw:
        text = answer.decode() if isinstance(answer, bytes) else answer
        assert harness.raw_marker in text
    for result in results:
        leaked = [v for v in _values(result) if harness.raw_marker in f"{v!r} {v!s}"]
        assert leaked == [], type(result).__name__


def every_version_has_a_sample(harness: Harness) -> None:
    """AC-ENG-37: one stored sample for each version, from 1 to the current one, every section."""
    samples = harness.stored_samples()
    expected = set(range(1, harness.adapter_class.field_schema.version + 1))
    assert set(samples) == expected, (
        f"sample versions {sorted(samples)}, expected {sorted(expected)}"
    )
    for version, sample in samples.items():
        assert set(sample.sections) == set(FieldSection), f"version {version}: a section is missing"


def every_sample_reaches_current(harness: Harness, caplog: pytest.LogCaptureFixture) -> None:
    """AC-ENG-37: each sample, through ``current_section`` of SPEC-04 (what it applies when it
    reads), is valid in the current schema; a step that logs while it runs fails (design §3.6)."""
    adapter_class = harness.adapter_class
    for version, sample in sorted(harness.stored_samples().items()):
        for section in FieldSection:
            failure: FieldDataOutdated | None = None
            caplog.clear()
            with caplog.at_level(logging.DEBUG), capture_logs() as structured:
                try:
                    current_section(
                        adapter_class,
                        section,
                        sample.sections[section],
                        stored_version=version,
                        secret_names=sample.secret_names,
                    )
                except FieldDataOutdated as error:
                    failure = error  # its text has no values (C-06)
            where = f"version {version}, {section.value}"
            assert failure is None, f"{where}: {failure}"
            # Counted, never shown: a step's record may carry what it read.
            emitted = len(caplog.records) + len(structured)
            assert emitted == 0, f"{where}: a migration step logged {emitted} record(s)"


def _values(dto: object) -> list[Any]:
    found: list[Any] = [dto]
    if is_dataclass(dto):
        for field in fields(dto):
            found += _values(getattr(dto, field.name))
    elif isinstance(dto, tuple):
        for item in dto:
            found += _values(item)
    return found
