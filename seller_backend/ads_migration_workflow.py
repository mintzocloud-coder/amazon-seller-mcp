"""Fail-closed safety policy for Sponsored Brands V3 migration jobs.

The provider contract says a staged migration creates a new campaign identifier
that is not visible through the V4 campaign-list API and does not create every
campaign entity.  That is the only migration mode this gateway can start
without risking activation or copying the source campaign's live state.
"""

from .errors import Blocked


MIGRATION_SAFE_KEYS = frozenset({
    'POST /sb/v4/legacyCampaigns/migrationJob',
})


def _identifier(value, label):
    if not isinstance(value, str):
        raise ValueError(f'{label} must be a string')
    value = value.strip()
    if not value or len(value) > 100 or not value.isascii():
        raise ValueError(f'Invalid {label}')
    return value


def validate_staged_migration(operation, body):
    """Accept only bounded, provider-defined staging jobs with no live state.

    Non-staged migration inherits the V3 campaign status unless the only
    documented override, ENABLED, is supplied.  Both cases can create serving
    campaigns, so they remain deliberately blocked.
    """
    if operation not in MIGRATION_SAFE_KEYS:
        raise ValueError('Unsupported Sponsored Brands migration workflow')
    if not isinstance(body, dict):
        raise ValueError('Migration request object required')
    allowed = {
        'campaignIds', 'isStagedMigration', 'enableThemeTargeting',
        'brandEntityId',
    }
    if set(body) - allowed:
        if 'newCampaignState' in body:
            raise Blocked('migration_campaign_state_override_not_safe')
        raise ValueError('Unexpected migration field')
    if body.get('isStagedMigration') is not True:
        raise Blocked('only_non_serving_staged_migration_is_allowed')
    # Disable automatic theme targeting even in staging, so the staged result
    # cannot silently acquire broader targeting if it is later inspected or
    # copied by a human operator.
    if body.get('enableThemeTargeting') is not False:
        raise Blocked('staged_migration_requires_theme_targeting_disabled')
    campaign_ids = body.get('campaignIds')
    if not isinstance(campaign_ids, list) or not 1 <= len(campaign_ids) <= 20:
        raise ValueError('One to twenty campaignIds required')
    normalized = [_identifier(value, 'campaignId') for value in campaign_ids]
    if len(normalized) != len(set(normalized)):
        raise ValueError('Duplicate campaignId')
    if 'brandEntityId' in body:
        _identifier(body['brandEntityId'], 'brandEntityId')
    return normalized
