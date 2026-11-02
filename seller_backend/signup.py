"""Opt-in bootstrap for principals verified by the hosted OIDC callback.

This is not an authentication API. Call only after cryptographic OIDC validation;
it deliberately accepts neither a company selector nor an administrator flag.
"""
import re
import secrets

from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError

from .store import companies, identities


def bootstrap_verified_identity(store, subject, *, enabled=False):
    """Return the existing identity, or atomically create its isolated company.

    The subject primary key arbitrates concurrent first logins. The losing
    transaction rolls back its company and audit as well as the identity insert.
    """
    if not isinstance(subject, str) or not re.fullmatch(r'oidc:[0-9a-f]{64}', subject):
        raise ValueError('An issuer-qualified OIDC principal is required')
    try:
        return store.identity(subject)
    except PermissionError:
        if enabled is not True:
            raise
    company = 'company_' + secrets.token_hex(16)
    try:
        with store.engine.begin() as db:
            db.execute(insert(companies).values(id=company, enabled=True,
                policy_version=secrets.token_hex(16)))
            db.execute(insert(identities).values(subject=subject, company=company, admin=False))
            store.record(db, subject, company, 'identity.self_service_created')
    except IntegrityError as conflict:
        # A concurrent verified login can win the unique subject insertion.
        # If no winner exists, preserve the database error (e.g. ID collision).
        try:
            return store.identity(subject)
        except PermissionError:
            raise conflict
    return store.identity(subject)
