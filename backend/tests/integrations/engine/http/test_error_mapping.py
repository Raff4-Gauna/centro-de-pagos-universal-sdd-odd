"""HTTP answers and failures → the engine's taxonomy (SPEC-03 design §3.7, ADR-0013; Q-326 a))."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from apps.integrations import engine
from apps.integrations.engine import ErrorReason
from apps.integrations.engine.http import errors

CODE = "fake"
NOW = datetime(2026, 12, 9, 12, tzinfo=UTC)
SECRET_URL = "https://provider.test/v1/charges?access_token=fake-secret-in-url"  # noqa: S105
REQUEST = httpx.Request("POST", SECRET_URL)


def failure(kind: type[httpx.TransportError]) -> httpx.TransportError:
    return kind(f"failed calling {SECRET_URL}", request=REQUEST)


def test_AC_ENG_04_read_503_is_unavailable_and_retryable() -> None:
    error = errors.status_error(CODE, 503, mutating=False)
    assert isinstance(error, engine.ProviderUnavailable)
    assert (error.retryable, error.reason, error.provider_code) == (
        True,
        ErrorReason.PROVIDER_UNAVAILABLE,
        CODE,
    )


@pytest.mark.parametrize("status", [500, 502, 504, 599])
def test_RN_ENG_05_read_5xx_is_unavailable(status: int) -> None:
    assert type(errors.status_error(CODE, status, mutating=False)) is engine.ProviderUnavailable


def test_AC_ENG_04_401_is_auth_error_not_retryable() -> None:
    error = errors.default_4xx_error(CODE, 401)
    assert isinstance(error, engine.ProviderAuthError)
    assert (error.retryable, error.reason) == (False, ErrorReason.PROVIDER_AUTH_ERROR)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (400, engine.ProviderValidationError),
        (422, engine.ProviderValidationError),
        (403, engine.ProviderAuthError),
        (404, engine.ProviderNotFound),
        (409, engine.ProviderRejected),  # an idempotency conflict is told apart by the adapter
        (402, engine.ProviderRejected),
        (499, engine.ProviderRejected),
    ],
)
def test_RN_ENG_05_default_4xx(status: int, expected: type[engine.IntegrationError]) -> None:
    error = errors.default_4xx_error(CODE, status, provider_error_code="bad_param")
    assert type(error) is expected
    assert not error.retryable
    assert error.provider_error_code == "bad_param"


@pytest.mark.parametrize("status", [200, 399, 500, True, "404"])
def test_RN_ENG_05_default_4xx_only_takes_a_4xx(status: object) -> None:
    with pytest.raises(engine.ContractValueError):
        errors.default_4xx_error(CODE, status)  # type: ignore[arg-type]


@pytest.mark.parametrize("status", [200, 201, 204, 302, 400, 401, 404, 409, 428, 600])
def test_RN_ENG_05_2xx_to_4xx_are_not_raised(status: int) -> None:
    assert errors.status_error(CODE, status, mutating=True) is None
    assert errors.status_error(CODE, status, mutating=False) is None


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_AC_ENG_32_write_5xx_is_unknown_not_retryable(status: int) -> None:
    error = errors.status_error(CODE, status, mutating=True)
    assert type(error) is engine.ProviderUnknown
    assert (error.retryable, error.reason) == (False, ErrorReason.PROVIDER_UNKNOWN)


@pytest.mark.parametrize("kind", [httpx.ReadTimeout, httpx.WriteTimeout, httpx.TimeoutException])
def test_AC_ENG_32_write_timeout_after_send_is_unknown(kind: type[httpx.TransportError]) -> None:
    error = errors.transport_error(CODE, failure(kind), mutating=True)
    assert type(error) is engine.ProviderUnknown
    assert (error.retryable, error.reason) == (False, ErrorReason.TIMEOUT)


@pytest.mark.parametrize("kind", [httpx.ReadError, httpx.RemoteProtocolError, httpx.WriteError])
def test_RN_ENG_11_other_failure_after_send_is_ambiguous_in_a_write(
    kind: type[httpx.TransportError],
) -> None:
    written = errors.transport_error(CODE, failure(kind), mutating=True)
    read = errors.transport_error(CODE, failure(kind), mutating=False)
    assert (type(written), written.reason) == (engine.ProviderUnknown, ErrorReason.PROVIDER_UNKNOWN)
    assert (type(read), read.reason) == (
        engine.ProviderUnavailable,
        ErrorReason.PROVIDER_UNAVAILABLE,
    )


@pytest.mark.parametrize("kind", [httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout])
@pytest.mark.parametrize("mutating", [True, False])
def test_AC_ENG_32_connect_error_before_send_is_connection_failed(
    kind: type[httpx.TransportError], mutating: bool
) -> None:
    error = errors.transport_error(CODE, failure(kind), mutating=mutating)
    assert type(error) is engine.ProviderUnavailable
    assert (error.retryable, error.reason) == (True, ErrorReason.CONNECTION_FAILED)


def test_AC_ENG_25_read_timeout_is_unavailable_timeout() -> None:
    error = errors.transport_error(CODE, failure(httpx.ReadTimeout), mutating=False)
    assert type(error) is engine.ProviderUnavailable
    assert (error.retryable, error.reason) == (True, ErrorReason.TIMEOUT)


def test_RN_ENG_05_unreadable_answer_follows_the_write_rule() -> None:
    written, read = (errors.unreadable(CODE, mutating=flag) for flag in (True, False))
    assert (type(written), written.reason) == (
        engine.ProviderUnknown,
        ErrorReason.RESPONSE_UNREADABLE,
    )
    assert (type(read), read.reason) == (
        engine.ProviderUnavailable,
        ErrorReason.RESPONSE_UNREADABLE,
    )


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("120", timedelta(seconds=120)),
        (" 0 ", timedelta(0)),
        ("Wed, 09 Dec 2026 12:01:30 GMT", timedelta(seconds=90)),
        ("Wed, 09 Dec 2026 11:59:00 GMT", timedelta(0)),  # already past: no wait
        ("Wed, 09 Dec 2026 12:00:10 -0000", timedelta(seconds=10)),
        (None, None),
        ("", None),
        ("-5", None),
        ("1.5", None),
        ("soon", None),
        ("9999999999", timedelta(seconds=9_999_999_999)),  # ten digits, the most
        ("99999999999", None),  # more than ten digits
        ("١٢٠", None),  # digits, but not ASCII ones
    ],
)
def test_RN_ENG_07_retry_after_seconds_and_http_date(
    header: str | None, expected: timedelta | None
) -> None:
    assert errors.parse_retry_after(header, NOW) == expected
    error = errors.status_error(CODE, 429, mutating=True, retry_after=header, now=NOW)
    assert isinstance(error, engine.ProviderRateLimited)
    assert (error.retryable, error.retry_after) == (True, expected)


def test_RN_ENG_18_httpx_message_is_discarded() -> None:
    for kind in (httpx.ConnectError, httpx.ReadTimeout, httpx.ReadError):
        for mutating in (True, False):
            error = errors.transport_error(CODE, failure(kind), mutating=mutating)
            shown = f"{error} {error!r} {error.args}"
            assert "fake-secret-in-url" not in shown
            assert "provider.test" not in shown
            # Raising it ``from None`` is the client's, and its test (T-ENG-25).
            assert error.provider_error_code is None


def test_RN_ENG_07_retry_after_needs_now_in_utc() -> None:
    with pytest.raises(engine.ContractValueError):
        errors.parse_retry_after("120", NOW.replace(tzinfo=None))


@pytest.mark.parametrize(
    "kind", [httpx.UnsupportedProtocol, httpx.LocalProtocolError, httpx.ProxyError]
)
def test_RN_ENG_11_unclear_failure_before_send_is_taken_as_sent(
    kind: type[httpx.TransportError],
) -> None:
    # Pending decision (O-17): today only a connection failure counts as "not sent".
    assert (
        type(errors.transport_error(CODE, failure(kind), mutating=True)) is engine.ProviderUnknown
    )
