"""E2E smoke of integrations with the ``FakeAdapter`` (T-INT-52, SPEC-04, design.md §9).

Usage, against a running stack with dev settings, ``IDENTITY_OIDC_PROVIDER=fake`` and
``FEATURE_INTEGRATIONS_PROVIDER_FAKE=true``:
    python3 scripts/e2e_integrations.py --manage "COMMAND" --operator EMAIL
        [--frontend-url URL] [--provider-url URL] [--run-id ID]

The arguments and the prerequisites are those of ``e2e_tenancy.py``, whose steps it reuses: the
operator creates a company by command, its owner logs in by the link and invites an ``admin``,
who logs in in a browser of their own and does the rest through the BFF, as the app would:

- AC-INT-01: the catalog offers ``fake`` with ``POS_MANAGEMENT``; creating an integration tests
  the credentials (``connected``), it is ``active``, ``created_by`` is the admin and the list has
  it; "Probar conexión" answers ``connected`` with the same account.
- AC-INT-35: a branch, its link with a Store the provider creates, and a register in ``create``
  mode: the POS the provider made is the register's and ``provider-pos`` lists it. Importing that
  same POS for another register is ``409 conflict`` and creates nothing.
- AC-INT-33: disconnecting leaves it ``disconnected``, ``unverified``, without credentials and
  with its account; the links and registers do not change; ``DELETE`` is ``405``; reactivating
  without a set is ``400`` and it stays disconnected; with a set of the same account it is
  ``active`` and ``connected`` again.

**Not covered here:** importing a POS that no register has: the fake provider only creates one for
a register (``ensure_pos``), so the backend tests of T-INT-39 and T-INT-40 cover it. The audit
events and the stored rows are left to the backend tests too. The fake provider keeps its Stores
and POS in the memory of one process: with more than one gunicorn worker the register may land in
a process without the link's Store (``provider_not_found``): run the backend with one worker and
several threads, as ``infra/README.md`` ("El proveedor `fake`") says.

The token of the run is random (``fake-e2e-<run>-<hex>``): its account is new every run, so the
script runs again on the same stack. No response may carry it. Nothing secret is printed: no
token, link, cookie, email nor command output; a failure is ``e2e failed [<step>]: <detail>``.
Exit 0 ok, 1 failed, 2 invalid arguments. Standard library.
"""

from __future__ import annotations

import argparse
import re
import secrets
import shlex
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from e2e_login import Browser, E2EError, Response, http_origin, ok
from e2e_tenancy import (
    BRANCHES_PATH,
    Config,
    call,
    create_org,
    expect,
    invite,
    owner_joins,
    person,
)

PROVIDER = "fake"
POS_MANAGEMENT = "pos_management"
ME_PATH = "/api/me/"
CATALOG_PATH = "/api/integration-providers/"
INTEGRATIONS_PATH = "/api/integrations/"
LINKS_PATH = "/api/branch-links/"
REGISTERS_PATH = "/api/cash-registers/"
FLAG = "FEATURE_INTEGRATIONS_PROVIDER_FAKE"


def new_token(run_id: str) -> str:
    """A token of the ``FakeAdapter`` (``fake-[A-Za-z0-9-]{4,64}``) whose account is new."""
    return f"fake-e2e-{run_id}-{secrets.token_hex(8)}"


@dataclass(frozen=True)
class Session:
    """The admin's browser in the run's company, and the token that must never come back."""

    browser: Browser
    org: str
    token: str

    def send(self, step: str, method: str, path: str, body: object = None) -> Response:
        response = call(self.browser, method, path, org=self.org, body=body)
        headers = (text for header in response.headers for text in header)
        if any(self.token in text for text in (response.body, *headers)):
            raise E2EError(step, "a response carries the token")  # RN-INT-04
        return response

    def answer(self, step: str, method: str, path: str, status: int, body: object = None) -> Any:
        found = expect(step, self.send(step, method, path, body), status)
        if not isinstance(found, dict | list):
            raise E2EError(step, "the answer is not JSON")
        return found

    def listed(self, step: str, path: str) -> list[dict[str, Any]]:
        """One page of a list of SPEC-00 (``{count, next, previous, results}``), as ``rows()``."""
        body = self.answer(step, "GET", f"{path}?page_size=200", 200)
        results = body.get("results") if isinstance(body, dict) else None
        if not isinstance(results, list) or body.get("next") is not None:
            raise E2EError(step, "not one page of results")
        if not all(isinstance(row, dict) for row in results):
            raise E2EError(step, "a row is not an object")
        return results


def field(step: str, body: Any, *keys: str) -> Any:
    """``body[k1][k2]…``, or the step fails naming the path."""
    value = body
    for key in keys:
        if not isinstance(value, dict) or key not in value:
            raise E2EError(step, f"the answer has no {'.'.join(keys)}")
        value = value[key]
    return value


def shown_value(value: object) -> str:
    """A status, a code, a flag or ``None``; an id, an account or an object is not echoed."""
    if value is None or isinstance(value, bool):
        return repr(value)
    if isinstance(value, str) and re.fullmatch(r"[a-z_]{1,40}", value):
        return repr(value)
    return "another value"


def expect_value(step: str, body: Any, wanted: object, *keys: str) -> None:
    found = field(step, body, *keys)
    if found != wanted:
        detail = f"{'.'.join(keys)} is {shown_value(found)}, expected {shown_value(wanted)}"
        raise E2EError(step, detail)


def admin_of(config: Config) -> Session:
    """A company of the run, its owner, and an ``admin`` they invite, logged in on their own."""
    company = create_org(config, "A", config.email("owner"))
    ok("org")
    owner = owner_joins(config, company, "owner", "A")
    ok("owner")
    invite("invite-admin", owner, company.id, config.email("admin"), "admin")
    admin = person(config, "admin")
    ok("admin")
    return Session(admin, company.id, new_token(config.run_id))


def check_catalog(session: Session) -> None:
    step = "catalog"
    entries = session.answer(step, "GET", CATALOG_PATH, 200)
    fake = [e for e in entries if isinstance(e, dict) and e.get("provider_code") == PROVIDER]
    if not fake:
        raise E2EError(step, f"the provider {PROVIDER} is not offered ({FLAG} on dev settings)")
    if POS_MANAGEMENT not in fake[0].get("capabilities", []):
        raise E2EError(step, f"the provider {PROVIDER} does not declare {POS_MANAGEMENT}")
    ok(step)


def create_integration(session: Session, run_id: str) -> dict[str, Any]:
    """AC-INT-01: created after a ``connected`` test, active, by the admin, and listed."""
    step = "create"
    me = session.answer(step, "GET", ME_PATH, 200)
    asked = {
        "provider_code": PROVIDER,
        "name": f"E2E {run_id}",
        "environment": "test",
        "credentials": {"api_token": session.token},
    }
    created = session.answer(step, "POST", INTEGRATIONS_PATH, 201, asked)
    expect_value(step, created, "connected", "connection_test", "result")
    expect_value(step, created, "active", "status")
    expect_value(step, created, "connected", "connection_status")
    expect_value(step, created, field(step, me, "id"), "management", "created_by_id")
    if not field(step, created, "management", "account_id"):
        raise E2EError(step, "the account of a connected integration is unknown")
    ok(step)
    listed = {row.get("id") for row in session.listed("list", INTEGRATIONS_PATH)}
    if field(step, created, "id") not in listed:
        raise E2EError("list", "the new integration is not listed")
    ok("list")
    step = "test-connection"
    path = f"{INTEGRATIONS_PATH}{created['id']}/test-connection/"
    tested = session.answer(step, "POST", path, 200)
    expect_value(step, tested, "connected", "connection_status")
    expect_value(step, tested, created["management"]["account_id"], "account_id")
    ok(step)
    return dict(created)


def add_register(session: Session, integration: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """AC-INT-35: a link with a new Store, then a register whose POS the provider creates."""
    branch = session.answer("branch", "POST", BRANCHES_PATH, 201, {"name": "E2E"})
    ok("branch")
    ids = {"branch_id": field("branch", branch, "id"), "integration_id": integration}
    step = "link"
    asked = {**ids, "store_mode": "create", "data": {"location": "E2E"}}
    link = session.answer(step, "POST", LINKS_PATH, 201, asked)
    expect_value(step, link, "created", "store_origin")
    if not field(step, link, "store_ref"):
        raise E2EError(step, "the link has no Store")
    ok(step)
    step = "cash-register"
    asked = {**ids, "name": "Caja E2E", "mode": "create"}
    register = session.answer(step, "POST", REGISTERS_PATH, 201, asked)
    expect_value(step, register, "created", "origin")
    expect_value(step, register, True, "is_active")
    ref = field(step, register, "provider_ref")
    if not ref:
        raise E2EError(step, "the register has no POS")
    ok(step)
    step = "provider-pos"
    listed = session.answer(step, "GET", f"{LINKS_PATH}{link['id']}/provider-pos/", 200)
    if ref not in {pos.get("ref") for pos in listed if isinstance(pos, dict)}:
        raise E2EError(step, "the register's POS is not listed in the link's Store")
    ok(step)
    step = "import-taken"
    asked = {**ids, "name": "Caja E2E importada", "mode": "import", "provider_ref": ref}
    refused = session.answer(step, "POST", REGISTERS_PATH, 409, asked)
    expect_value(step, refused, "conflict", "code")
    if len(registers_of(session, step, integration)) != 1:
        raise E2EError(step, "a refused import created a register")
    ok(step)
    return dict(link), dict(register)


def registers_of(session: Session, step: str, integration: str) -> list[dict[str, Any]]:
    listed = session.listed(step, REGISTERS_PATH)
    return [r for r in listed if r.get("integration_id") == integration]


def kept(row: dict[str, Any], *keys: str) -> tuple[object, ...]:
    return tuple(row.get(key) for key in keys)


def disconnect(
    session: Session, integration: dict[str, Any], link: dict[str, Any], register: dict[str, Any]
) -> None:
    """AC-INT-33: no credentials, account kept, nothing else changes; no delete; reactivation."""
    path = f"{INTEGRATIONS_PATH}{integration['id']}/"
    account = integration["management"]["account_id"]
    step = "disconnect"
    done = session.answer(step, "POST", f"{path}disconnect/", 200)
    expect_value(step, done, "disconnected", "status")
    expect_value(step, done, "unverified", "connection_status")
    expect_value(step, done, None, "management", "credentials")
    expect_value(step, done, account, "management", "account_id")
    ok(step)
    step = "kept"
    links = [kept(r, "id", "store_ref", "is_active") for r in session.listed(step, LINKS_PATH)]
    if links != [kept(link, "id", "store_ref", "is_active")]:
        raise E2EError(step, "the links changed with the disconnection")
    registers = [
        kept(r, "id", "provider_ref", "is_active")
        for r in registers_of(session, step, integration["id"])
    ]
    if registers != [kept(register, "id", "provider_ref", "is_active")]:
        raise E2EError(step, "the registers changed with the disconnection")
    ok(step)
    session.answer("no-delete", "DELETE", path, 405)
    ok("no-delete")
    step = "reactivate-empty"
    refused = session.answer(step, "POST", f"{path}reactivate/", 400)
    expect_value(step, refused, "validation_error", "code")
    expect_value(step, session.answer(step, "GET", path, 200), "disconnected", "status")
    ok(step)
    step = "reactivate"
    asked = {"credentials": {"api_token": session.token}}
    back = session.answer(step, "POST", f"{path}reactivate/", 200, asked)
    expect_value(step, back, "connected", "connection_test", "result")
    expect_value(step, back, "active", "status")
    expect_value(step, back, account, "management", "account_id")
    ok(step)


def run(config: Config) -> None:
    session = admin_of(config)
    check_catalog(session)
    integration = create_integration(session, config.run_id)
    link, register = add_register(session, integration["id"])
    disconnect(session, integration, link, register)


def load_config(argv: Sequence[str] | None) -> Config:
    """The arguments of ``e2e_tenancy.py``, validated the same way."""
    parser = argparse.ArgumentParser(description="E2E smoke of integrations with the FakeAdapter.")
    parser.add_argument("--manage", required=True, help="how to run manage.py in the backend")
    parser.add_argument("--operator", required=True, help="an email of PLATFORM_OPERATOR_EMAILS")
    parser.add_argument("--frontend-url", type=http_origin, default="http://127.0.0.1:3000")
    parser.add_argument("--provider-url", type=http_origin, default=None)
    parser.add_argument("--run-id", default=None, help="1 to 16 lowercase letters or digits")
    args = parser.parse_args(argv)
    try:
        manage_argv = tuple(shlex.split(args.manage))
    except ValueError:
        parser.error("--manage is not a command line")
    if not manage_argv:
        parser.error("--manage is empty")
    operator = args.operator.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", operator):
        parser.error("--operator is not an address")
    run_id = args.run_id or secrets.token_hex(4)
    if not re.fullmatch(r"[a-z0-9]{1,16}", run_id):
        parser.error("--run-id must be 1 to 16 lowercase letters or digits")
    return Config(args.frontend_url, args.provider_url, manage_argv, operator, run_id)


def main(argv: Sequence[str] | None = None) -> int:
    config = load_config(argv)
    try:
        run(config)
    except E2EError as error:
        print(f"e2e failed [{error.step}]: {error.detail}", file=sys.stderr, flush=True)
        return 1
    print("e2e passed", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
