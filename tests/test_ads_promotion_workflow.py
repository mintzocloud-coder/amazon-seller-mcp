import pytest

from seller_backend.ads_promotion_workflow import promotion_request


def test_promotion_group_creation_allows_only_existing_distinct_groups():
    parsed = promotion_request('POST /sp/targetPromotionGroups', {
        'adGroupId': '11', 'targetPromotionGroupName': 'safe',
        'existingCampaignDetails': [{'adGroupId': '22'}]},
        'application/vnd.sptargetpromotiongroup.v2+json', 10)
    assert parsed == {'ad_group_ids': ['11', '22']}


@pytest.mark.parametrize('body', [
    {'adGroupId': '11', 'targetPromotionGroupName': 'x',
     'newCampaignDetails': [{'name': 'live'}]},
    {'adGroupId': '11', 'targetPromotionGroupName': 'x',
     'existingCampaignDetails': [{'adGroupId': '11'}]},
])
def test_promotion_group_creation_rejects_expansion_or_duplicate_parent(body):
    with pytest.raises(ValueError):
        promotion_request('POST /sp/targetPromotionGroups', body,
                          'application/vnd.sptargetpromotiongroup.v2+json', 10)


def test_promotion_targets_require_bounded_explicit_bid():
    parsed = promotion_request('POST /sp/targetPromotionGroups/targets', {
        'targetPromotionGroupId': '33',
        'targets': [{'keywordTarget': {'keyword': 'shoe', 'matchType': 'EXACT', 'bid': 1.25}}]},
        'application/vnd.sptargetpromotiongrouptarget.v2+json', 10)
    assert parsed == {'promotion_group_id': '33'}
    with pytest.raises(ValueError):
        promotion_request('POST /sp/targetPromotionGroups/targets', {
            'targetPromotionGroupId': '33',
            'targets': [{'keywordTarget': {'keyword': 'shoe', 'matchType': 'EXACT', 'bid': 11}}]},
            'application/vnd.sptargetpromotiongrouptarget.v2+json', 10)
