"""Closed ``code``s and ``reason``s of SPEC-04 (design.md §6.2, §4.2). Pure: no Django.

The API errors themselves (``409``, ``400``…) are ``apps/integrations/errors.py``, with the routes;
here are only the closed values the domain decides with and the service stores in
``connection_reason`` or answers in ``reason``. A ``reason`` from the engine's taxonomy
(``provider_unavailable``, ``provider_rate_limited``, ``timeout``…, design.md §3.6) is stored as it
comes; these are the ones this module adds or fixes.
"""

from __future__ import annotations

from enum import StrEnum


class RejectCode(StrEnum):
    """Why saving a credential set (create, replace, reactivate) stores nothing (RN-INT-19, 22)."""

    CONNECTION_TEST_FAILED = "connection_test_failed"
    ACCOUNT_MISMATCH = "account_mismatch"
    ACCOUNT_ALREADY_CONNECTED = "account_already_connected"


class ConnectionTestFailedReason(StrEnum):
    """The closed ``reason`` of ``connection_test_failed`` (RN-INT-22, §6.2)."""

    AUTH_INVALID = "auth_invalid"
    PROVIDER_VALIDATION = "provider_validation"
    PROVIDER_REJECTED = "provider_rejected"
    PROVIDER_NOT_FOUND = "provider_not_found"


class ProviderRejectedReason(StrEnum):
    """The closed ``reason`` of ``provider_rejected``: the provider refused an operation of a link,
    a register or a list of Stores or POS (§4.6, §6.2)."""

    AUTH_INVALID = "auth_invalid"
    PROVIDER_VALIDATION = "provider_validation"
    PROVIDER_REJECTED = "provider_rejected"
    PROVIDER_NOT_FOUND = "provider_not_found"
    # list_stores or list_pos went over the adapter's limit.
    TOO_MANY_RESOURCES = "too_many_resources"
    # ensure_pos found the POS in another Store.
    POS_STORE_MISMATCH = "pos_store_mismatch"


class AccountReason(StrEnum):
    """``connection_reason`` of a test whose account cannot be kept (RN-INT-19, Q-423, Q-430 a))."""

    ACCOUNT_MISMATCH = "account_mismatch"
    ACCOUNT_ALREADY_CONNECTED = "account_already_connected"


class ResourceInactiveReason(StrEnum):
    """``reason`` of ``resource_inactive`` (Q-431 b))."""

    INTEGRATION_INACTIVE = "integration_inactive"
    BRANCH_INACTIVE = "branch_inactive"


class BranchLinkRequiredReason(StrEnum):
    """``reason`` of ``branch_link_required`` (RN-INT-12)."""

    MISSING = "missing"
    INACTIVE = "inactive"
