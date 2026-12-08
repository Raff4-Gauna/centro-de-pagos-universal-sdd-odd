"""Test settings: ``DJANGO_SETTINGS_MODULE=config.settings.test`` (pytest, CI ``tests`` job).

Same validation as dev: the CI job sets non-secret values for the required variables. The cache
is in memory so unit tests never need Redis (the throttle counts there too); integration tests that
do (throttling, /readyz) override it with the job's Redis. Each process generates its JWT key pair:
no key in the repo nor in the CI job (C-06).
"""

from __future__ import annotations

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import SecretStr

from apps.common.feature_flags import REGISTRY as FEATURE_REGISTRY
from apps.common.logging.setup import logging_config
from apps.integrations.keyring import TEST_KEYRING_ACTIVE_ID, TEST_KEYRING_TEXT
from config.settings.base import *  # noqa: F403
from config.settings.base import CACHE_KEY_PREFIX, INSTALLED_APPS, REST_FRAMEWORK
from config.settings.env import PlatformEnv, load_env, load_feature_flags

ROOT_URLCONF = "config.urls_dev"

# Test-only app (SPEC-02 design.md §9): ``Widget(TenantModel)`` exercises the tenant base before any
# business module exists. Never in base, dev or prod: its table only exists in test databases.
INSTALLED_APPS = [*INSTALLED_APPS, "tests.testapps.tenant_probe"]

_env = load_env(PlatformEnv)

SECRET_KEY = _env.DJANGO_SECRET_KEY.get_secret_value()
DEBUG = _env.DJANGO_DEBUG
ALLOWED_HOSTS = _env.DJANGO_ALLOWED_HOSTS
DATABASES = _env.databases()
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "KEY_PREFIX": CACHE_KEY_PREFIX,
    }
}
# Celery's broker is the same Redis (design.md §3.2.2). Set here, from the validated env, so Celery
# never reads CELERY_BROKER_URL from the environment itself (AC-PLT-06); hidden in error reports
# by the URL$ rule of CredentialSafeReporterFilter (C-06).
CELERY_BROKER_URL = str(_env.REDIS_URL.get_secret_value())
APP_VERSION = _env.APP_VERSION
# T-PLT-16 (RN-PLT-19): HubAnonRateThrottle reads the rate on every request; the proxies it
# trusts in X-Forwarded-For are DRF's NUM_PROXIES.
API_THROTTLE_ANON_RATE = _env.API_THROTTLE_ANON_RATE
REST_FRAMEWORK = {**REST_FRAMEWORK, "NUM_PROXIES": _env.TRUSTED_PROXY_COUNT}
LOGGING = logging_config(_env.LOG_LEVEL)
# RF-PLT-19: read through apps.common.feature_flags.is_enabled, never directly.
FEATURE_FLAGS = load_feature_flags(FEATURE_REGISTRY)
# The Hub's access JWT (ADR-0004 sec. 5), read through apps.identity.tokens.
IDENTITY_JWT_ISSUER = _env.IDENTITY_JWT_ISSUER
IDENTITY_JWT_AUDIENCE = _env.IDENTITY_JWT_AUDIENCE
_jwt_key = ec.generate_private_key(ec.SECP256R1())
IDENTITY_JWT_SIGNING_KID = "test-key"
IDENTITY_JWT_SIGNING_KEY = _jwt_key.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
).decode()
IDENTITY_JWT_VERIFICATION_KEYS = {
    IDENTITY_JWT_SIGNING_KID: _jwt_key.public_key()
    .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    .decode()
}
del _jwt_key

# Login with Google (design.md sec. 8.3), read through apps.identity.oidc.provider. The secret is
# masked in error reports by the SECRET rule of CredentialSafeReporterFilter (C-06).
IDENTITY_OIDC_PROVIDER = _env.IDENTITY_OIDC_PROVIDER
IDENTITY_GOOGLE_CLIENT_ID = _env.IDENTITY_GOOGLE_CLIENT_ID
IDENTITY_GOOGLE_CLIENT_SECRET = _env.IDENTITY_GOOGLE_CLIENT_SECRET.get_secret_value()
IDENTITY_GOOGLE_REDIRECT_URI = _env.IDENTITY_GOOGLE_REDIRECT_URI
# The app's origin of the invitation link (SPEC-02 design.md §6): fixed, so no CI variable is
# needed; a test that needs another one overrides it.
FRONTEND_BASE_URL = "http://localhost:3000"
# The one operator the commands accept in the suite (--operator), fixed like the origin above.
PLATFORM_OPERATOR_EMAILS = ("ops@hub.test",)

# The fake OIDC provider may run here (Q-122), on the host of Django's test client.
IDENTITY_FAKE_OIDC_ALLOWED = True
IDENTITY_FAKE_OIDC_BASE_URL = "http://testserver"

# The fixed synthetic keyring of the suite (ADR-0003 §4, Q-435), never the environment's: no CI
# variable is needed and no developer key reaches a test. prod.py refuses it.
INTEGRATIONS_CREDENTIAL_KEYS = SecretStr(TEST_KEYRING_TEXT)
INTEGRATIONS_CREDENTIAL_ACTIVE_KEY = SecretStr(TEST_KEYRING_ACTIVE_ID)

# No adapter, whatever base.py has: a test registers its own (tests.fakes.engine.registry_override).
INTEGRATIONS_PROVIDERS = ()

# Every audit event of the suite stays in memory, where the tests read it (design.md §9).
AUDIT_SINK = "apps.common.audit.sinks.RecordingSink"

# Drop the env object: it must not outlive the settings it fed (C-06).
del _env
