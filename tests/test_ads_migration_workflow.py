import pytest

from seller_backend.ads_migration_workflow import validate_staged_migration
from seller_backend.errors import Blocked


OPERATION = 'POST /sb/v4/legacyCampaigns/migrationJob'


def test_allows_only_bounded_non_serving_staging_job():
    assert validate_staged_migration(OPERATION, {
        'campaignIds': ['123', '456'],
        'isStagedMigration': True,
        'enableThemeTargeting': False,
        'brandEntityId': 'brand-1',
    }) == ['123', '456']


@pytest.mark.parametrize('body, reason', [
    ({'campaignIds': ['123'], 'isStagedMigration': False,
      'enableThemeTargeting': False},
     'only_non_serving_staged_migration_is_allowed'),
    ({'campaignIds': ['123'], 'isStagedMigration': True,
      'enableThemeTargeting': True},
     'staged_migration_requires_theme_targeting_disabled'),
    ({'campaignIds': ['123'], 'isStagedMigration': True,
      'enableThemeTargeting': False, 'newCampaignState': 'ENABLED'},
     'migration_campaign_state_override_not_safe'),
])
def test_blocks_any_mode_that_can_create_serving_campaigns(body, reason):
    with pytest.raises(Blocked, match=reason):
        validate_staged_migration(OPERATION, body)


def test_rejects_duplicates_and_unbounded_batches():
    with pytest.raises(ValueError, match='Duplicate'):
        validate_staged_migration(OPERATION, {
            'campaignIds': ['123', '123'],
            'isStagedMigration': True,
            'enableThemeTargeting': False,
        })
    with pytest.raises(ValueError, match='One to twenty'):
        validate_staged_migration(OPERATION, {
            'campaignIds': [str(value) for value in range(21)],
            'isStagedMigration': True,
            'enableThemeTargeting': False,
        })


def test_rejects_unknown_operation_and_fields():
    body = {'campaignIds': ['123'], 'isStagedMigration': True,
            'enableThemeTargeting': False}
    with pytest.raises(ValueError, match='Unsupported'):
        validate_staged_migration('POST /wrong', body)
    with pytest.raises(ValueError, match='Unexpected'):
        validate_staged_migration(OPERATION, dict(body, surprise=True))
