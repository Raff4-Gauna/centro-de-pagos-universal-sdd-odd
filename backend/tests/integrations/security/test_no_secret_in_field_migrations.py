"""No stored value in what the field migration paths say (RNF-INT-01, C-06; design.md §12.4, §12.7).

A synthetic value in ``public_fields`` and one in a sealed secret go through every path that reads
stored data through the schema migration (T-INT-58): a resolution that migrates, one that fails
closed, the detail that falls back to the declared fields, a ``PATCH`` compared against stored data
that can't be carried and a replacement over an outdated configuration. Then the search of
``leaks.py`` runs over the logs, the audit events and the errors raised: none has either value,
whole, in part or encoded. The answers and the tables are not searched: the detail shows the
public value and the row keeps it, by design (RN-INT-04 only hides secrets).
"""

from __future__ import annotations

from dataclasses import asdict

import pytest

from apps.common.tenancy.current import tenant_scope
from apps.integrations.api.representation import integration_views
from apps.integrations.domain.credential_cipher import seal
from apps.integrations.domain.field_data import FieldDataOutdated
from apps.integrations.errors import FieldDataOutdatedConflict
from apps.integrations.keyring import get_keyring
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.services.replace_credentials import replace_credentials
from apps.integrations.services.resolve_context import resolve_integration_context
from apps.integrations.services.update_integration import update_integration
from tests.fakes.engine import registry_override
from tests.fakes.field_migrations import MIGRATED_ADAPTER, RAISING_ADAPTER
from tests.integrations.security.leaks import Watch, assert_clean, new_core, new_set
from tests.integrations.services.test_lifecycle_deactivate_reactivate import admin_of
from tests.integrations.services.test_resolve_context import new_integration, task_ctx
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = pytest.mark.django_db

OUTDATED = "integrations.field_data_outdated"


def test_RNF_INT_01_migration_paths_leak_no_secret(watch: Watch) -> None:
    organization = new_org("A")
    public_value, secrets = f"fake-{new_core()}", new_set()
    integration = new_integration(organization, public={"account_name": public_value})
    sealed = seal(get_keyring(), organization.id, integration.pk, secrets)
    CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk).update(
        ciphertext=sealed.blob, secret_field_names=sorted(secrets)
    )
    rows = Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk)
    rows.update(provider_code=MIGRATED_ADAPTER.provider_code)
    task, admin = task_ctx(organization), admin_of(organization)
    errors: list[str] = []

    with registry_override(MIGRATED_ADAPTER, RAISING_ADAPTER), tenant_scope(task):
        context = resolve_integration_context(task, integration.pk)
        assert context.credentials.get("account_label") == public_value
        assert context.credentials.get("api_token") == secrets["api_token"]
        rows.update(provider_code=RAISING_ADAPTER.provider_code)
        with pytest.raises(FieldDataOutdated) as resolving:
            resolve_integration_context(task, integration.pk)
        errors.append(f"{resolving.value} {resolving.value!r}")
    with registry_override(MIGRATED_ADAPTER, RAISING_ADAPTER), tenant_scope(admin):
        integration_views(admin, rows.all())
        update_integration(admin, integration.pk, {"configuration": {"max_items": 5}})
        rows.update(provider_code=MIGRATED_ADAPTER.provider_code, field_schema_version=4)
        with pytest.raises(FieldDataOutdatedConflict) as replacing:
            replace_credentials(admin, integration.pk, credentials=new_set())
        errors.append(f"{replacing.value} {replacing.value!r}")

    logged = [line for line in watch.read_logs() if line["message"] == OUTDATED]
    assert {line["operation"] for line in logged} == {"resolve", "read_detail", "edit"}
    places = watch.places()
    searched = {
        "logs on stdout": places["logs on stdout"],
        "log records": places["log records"],
        "audit events": repr([asdict(event) for event in watch.sink.events]),
        "errors": "\n".join(errors),
    }
    assert_clean(searched, public_value, *secrets.values())
