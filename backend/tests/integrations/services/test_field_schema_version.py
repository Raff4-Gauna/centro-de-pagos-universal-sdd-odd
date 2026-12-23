"""The schema version columns of migration 0005 (RN-INT-28, RNF-INT-06; design.md §12.2; T-INT-56).

On the real database: a row inserted without the column (a process older than 0005 during the
deploy) gets version 1 from ``db_default``; a version below 1 is refused by the constraint of each
table; reverting 0005 refuses while a row has a version above 1, because the code before it would
read those data as version 1 (C-17). The full round trip runs in the CI ``migrations`` job.
"""

from __future__ import annotations

import uuid
from importlib import import_module
from typing import Any

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.operations import RunSQL
from django.db.models import Model

from apps.integrations.models import CredentialSet, Integration
from apps.integrations.models.integration import new_webhook_route_key
from tests.integrations.services.test_resolve_context import new_integration
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = pytest.mark.django_db

MIGRATION = import_module("apps.integrations.migrations.0005_field_schema_version")
GUARD_MESSAGE = "integrations 0005: a row has field_schema_version above 1"
COLUMN = "field_schema_version"


def copy_without_version(model: type[Model], pk: uuid.UUID, **overrides: object) -> uuid.UUID:
    """Inserts a copy of the row ``pk`` naming every column but the version, as old code does."""
    table = model._meta.db_table
    columns = [field.column for field in model._meta.concrete_fields if field.column != COLUMN]
    new_id = uuid.uuid4()
    values: dict[str, Any] = {"id": new_id, **overrides}
    selected = ", ".join("%s" if column in values else column for column in columns)
    params = [values[column] for column in columns if column in values]
    with connection.cursor() as cursor:
        cursor.execute(
            f"INSERT INTO {table} ({', '.join(columns)}) "  # noqa: S608 - names from the model
            f"SELECT {selected} FROM {table} WHERE id = %s",
            [*params, pk],
        )
    return new_id


def test_RN_INT_28_insert_without_column_gets_version_one() -> None:
    integration = new_integration(new_org("A"))
    credential_set = CredentialSet.objects.unscoped(PLATFORM).get(integration_id=integration.pk)

    copied = copy_without_version(
        Integration, integration.pk, name="Copia", webhook_route_key=new_webhook_route_key()
    )
    copied_set = copy_without_version(CredentialSet, credential_set.pk, integration_id=copied)

    assert Integration.objects.unscoped(PLATFORM).get(pk=copied).field_schema_version == 1
    assert CredentialSet.objects.unscoped(PLATFORM).get(pk=copied_set).field_schema_version == 1


@pytest.mark.parametrize(
    ("model", "constraint"),
    [
        (Integration, "integration_field_schema_version_positive"),
        (CredentialSet, "credentialset_field_schema_version_positive"),
    ],
)
@pytest.mark.parametrize("version", [0, -1])
def test_RN_INT_28_version_below_one_is_rejected(
    model: type[Model], constraint: str, version: int
) -> None:
    integration = new_integration(new_org("A"))
    field = "pk" if model is Integration else "integration_id"
    rows = model.objects.unscoped(PLATFORM).filter(  # type: ignore[attr-defined]
        **{field: integration.pk}
    )

    with pytest.raises(IntegrityError) as raised, transaction.atomic():
        rows.update(field_schema_version=version)

    assert constraint in str(raised.value)
    assert rows.get().field_schema_version == 1


def test_RNF_INT_06_reverse_0005_refuses_with_version_above_one() -> None:
    [*schema, guard] = MIGRATION.Migration.operations
    assert isinstance(guard, RunSQL)
    assert guard.sql == RunSQL.noop  # the way forward copies nor changes any data
    assert [type(operation).__name__ for operation in schema] == [
        "AddField",
        "AddField",
        "AddConstraint",
        "AddConstraint",
    ]
    integration = new_integration(new_org("A"))
    credential_set = CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk)

    # Everything in version 1: the guard lets the way back pass.
    assert isinstance(guard.reverse_sql, str)
    with connection.cursor() as cursor:
        cursor.execute(guard.reverse_sql)

    for rows in (Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk), credential_set):
        with transaction.atomic():
            rows.update(field_schema_version=2)
            executor = MigrationExecutor(connection)
            with pytest.raises(DatabaseError) as raised, transaction.atomic():
                executor.migrate([("integrations", "0004_cash_register")])
            assert GUARD_MESSAGE in str(raised.value)
            rows.update(field_schema_version=1)
    # Refused before any schema change: the columns are still there.
    assert Integration.objects.unscoped(PLATFORM).get(pk=integration.pk).field_schema_version == 1
