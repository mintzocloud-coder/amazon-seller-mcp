"""Backend-owned authority for selected SP-API grantless family operations.

Grantless operations authenticate the application, not a seller account.  They
must therefore neither consume nor require a tenant refresh token.  This module
keeps that exception narrow: only catalog policies with a pinned, allow-listed
scope and operator authority qualify.
"""
from dataclasses import dataclass
import hashlib
import re

from .errors import Blocked, Rejected


SCOPES = frozenset({
    'sellingpartnerapi::notifications',
    'sellingpartnerapi::migration',
    'sellingpartnerapi::client_credential:rotation',
})
_TENANT_KEYS = frozenset({
    'sellerid', 'sellingpartnerid', 'merchantid', 'marketplaceid',
    'marketplaceids', 'marketplaceidsfilter', 'profileid', 'profileids',
})


def _key(value):
    return re.sub(r'[^a-z0-9]', '', value.lower())


def _walk(value):
    if isinstance(value, dict):
        for name, item in value.items():
            yield _key(name), item
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def scope(policy):
    """Return the pinned grantless scope, or ``None`` for ordinary policies."""
    value = policy.get('grantless_scope')
    if value is None:
        if policy.get('grantless'):
            raise Blocked('grantless_scope_not_pinned')
        return None
    if value not in SCOPES or policy.get('grantless') is not True:
        raise Blocked('grantless_scope_not_allowed')
    if policy.get('authority') != 'operator':
        raise Blocked('grantless_requires_operator_policy')
    return value


def is_grantless(policy):
    return scope(policy) is not None


@dataclass(frozen=True)
class GrantlessAuthority:
    """Non-secret identity used only for quota partitioning and send fencing."""
    scope: str
    application_key: str

    @property
    def external_id(self):
        # Compatibility with the normal connection-shaped quota code.  This is
        # a one-way identifier, never the client/application identifier itself.
        return self.application_key


def authorize(store, config, subject, payload, entry, policy):
    """Authorize an application-scoped request without consulting connections."""
    selected_scope = scope(policy)
    if selected_scope is None:
        raise ValueError('Ordinary family policy is not grantless')
    if entry.get('provider') != 'seller':
        raise Blocked('grantless_requires_seller_provider')
    identity = store.identity(subject)
    if not identity.get('admin'):
        raise PermissionError('Application operator required')
    if payload.get('profile_id') is not None:
        raise ValueError('Profile is not accepted for grantless operations')
    request = {name: payload[name] for name in ('path_parameters', 'query', 'body')
               if name in payload}
    if any(name in _TENANT_KEYS for name, _ in _walk(request)):
        raise PermissionError('Tenant identifiers are forbidden in grantless operations')
    client_id = getattr(config, 'seller_id', '')
    if not isinstance(client_id, str) or not client_id:
        raise Blocked('grantless_application_credentials_unavailable')
    digest = hashlib.sha256(client_id.encode()).hexdigest()
    return GrantlessAuthority(selected_scope, 'grantless:' + digest)


def fence(store, config, subject, payload, entry, policy, expected):
    """Re-evaluate operator and application authority immediately before send."""
    try:
        current = authorize(store, config, subject, payload, entry, policy)
    except (PermissionError, ValueError, Blocked) as exc:
        raise Rejected('family_grantless_authority_revoked') from exc
    if current != expected:
        raise Rejected('family_grantless_authority_changed')


def job_is_grantless(payload):
    """Resolve durable family payloads through the fixed catalog and policy map."""
    if not isinstance(payload, dict):
        return False
    group, operation = payload.get('group'), payload.get('operation')
    if not isinstance(group, str) or not isinstance(operation, str):
        return False
    from .families import FamilyOperations
    return is_grantless(FamilyOperations.policy(group, operation))
