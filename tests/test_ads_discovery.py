import unittest
from seller_backend.gateway import _ads_profile_marketplace


def market(mid, country, currency, name='', domain=''):
    return {'id': mid, 'countryCode': country, 'defaultCurrencyCode': currency,
            'name': name, 'domainName': domain}


class AdsProfileMarketplaceTests(unittest.TestCase):
    def test_single_match_returned(self):
        participating = [market('A1F83G8C2ARO7P', 'GB', 'GBP', 'Amazon.co.uk', 'amazon.co.uk')]
        profile = {'countryCode': 'GB', 'currencyCode': 'GBP'}
        self.assertEqual(_ads_profile_marketplace(participating, profile)['id'], 'A1F83G8C2ARO7P')

    def test_retail_preferred_over_non_amazon_twin(self):
        participating = [
            market('A1F83G8C2ARO7P', 'GB', 'GBP', 'Amazon.co.uk', 'amazon.co.uk'),
            market('AZMDEXL2RVFNN', 'GB', 'GBP', 'Non-Amazon', 'non-amazon'),
        ]
        profile = {'countryCode': 'GB', 'currencyCode': 'GBP'}
        self.assertEqual(_ads_profile_marketplace(participating, profile)['id'], 'A1F83G8C2ARO7P')

    def test_ambiguous_matches_fail_closed(self):
        participating = [
            market('AAA', 'GB', 'GBP', 'Amazon.co.uk', 'amazon.co.uk'),
            market('BBB', 'GB', 'GBP', 'Amazon.co.uk', 'amazon.co.uk'),
        ]
        profile = {'countryCode': 'GB', 'currencyCode': 'GBP'}
        self.assertIsNone(_ads_profile_marketplace(participating, profile))

    def test_no_match_fails_closed(self):
        participating = [market('A28R8C7NBKEWEA', 'IE', 'EUR', 'Amazon.ie', 'amazon.ie')]
        profile = {'countryCode': 'GB', 'currencyCode': 'GBP'}
        self.assertIsNone(_ads_profile_marketplace(participating, profile))

    def test_currency_mismatch_does_not_match(self):
        participating = [market('A1F83G8C2ARO7P', 'GB', 'GBP', 'Amazon.co.uk', 'amazon.co.uk')]
        profile = {'countryCode': 'GB', 'currencyCode': 'EUR'}
        self.assertIsNone(_ads_profile_marketplace(participating, profile))
