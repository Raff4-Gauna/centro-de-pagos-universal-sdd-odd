"""AC-INT-08 (RN-INT-04, ADR-0003 §2-§3): the stored credential set has no secret in clear.

A set sealed with the settings' keyring (``get_keyring()``, the synthetic one of
``config.settings.test``) is written through the ORM and read back by plain SQL, as anyone with
access to the database (or a backup) would: no column holds a secret value, and only the keyring
opens the blob. Values are synthetic (``fake-secret-…``).
"""

from __future__ import annotations

import uuid

import pytest
from django.db import connection, transaction
from django.utils import timezone

from apps.common.tenancy.current import tenant_scope
from apps.identity.models import User
from apps.integrations.domain.credential_cipher import Sealed, open_sealed, seal
from apps.integrations.keyring import get_keyring
from apps.integrations.models import CredentialSet, Integration
from tests.tenancy.locking import new_org, system_ctx

pytestmark = pytest.mark.django_db

SECRETS = {
    "access_token": "fake-secret-access-at-rest",
    "webhook_secret": "fake-secret-webhook-at-rest",
}
PUBLIC = {"public_key": "fake-public-at-rest"}


def new_user() -> User:
    suffix = uuid.uuid4().hex[:12]
    return User.objects.create_user(google_sub=f"sub-{suffix}", email=f"{suffix}@hub.test")


def test_AC_INT_08_stored_set_has_no_plaintext_secret() -> None:
    organization = new_org("A")
    ctx = system_ctx(organization.id)
    keyring = get_keyring()
    with tenant_scope(ctx), transaction.atomic():
        integration = Integration.objects.for_tenant(ctx).create(
            provider_code="fake", name="Cuenta 1", environment="test", created_by=new_user()
        )
        sealed = seal(keyring, organization.id, integration.id, SECRETS)
        CredentialSet.objects.for_tenant(ctx).create(
            integration=integration,
            version=1,
            key_id=sealed.key_id,
            format_version=sealed.format_version,
            ciphertext=sealed.blob,
            public_fields=PUBLIC,
            secret_field_names=sorted(SECRETS),
            credentials_updated_at=timezone.now(),
            updated_by=new_user(),
        )

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT row_to_json(c)::text, ciphertext, key_id, format_version"
            " FROM integrations_credentialset c WHERE integration_id = %s",
            [integration.id],
        )
        [(row_text, ciphertext, key_id, format_version)] = cursor.fetchall()

    stored = bytes(ciphertext)
    for value in SECRETS.values():
        assert value not in row_text
        assert value.encode() not in stored
        assert value.encode().hex() not in row_text
    # What is in clear is what may be: the public field and the names of the secret ones.
    assert "fake-public-at-rest" in row_text
    assert "access_token" in row_text
    assert key_id == keyring.active_id
    row = Sealed(key_id=key_id, format_version=format_version, blob=stored)
    assert open_sealed(keyring, organization.id, integration.id, row) == SECRETS
