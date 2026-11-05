"""Reviewed policies for the commerce families in the pinned rollout plan.

This is an explicit allowlist, not HTTP-verb-derived authorization. In particular,
fee estimates, batch pricing, replenishment searches and A+ validation are reads.
Readbacks provide evidence for reconciliation, never proof based on HTTP success
alone. Quotas cite the pinned model, with conservative limits where undocumented.
"""

POLICIES = {('seller_api_aplus_content', 'GET /aplus/2020-11-01/contentDocuments'): {'read_only': True,
                                                                          'rate': 10.0,
                                                                          'burst': 10,
                                                                          'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#searchContentDocuments '
                                                                                          'usage plan',
                                                                          'authority': 'seller',
                                                                          'sensitive_response': False,
                                                                          'response_mode': 'redacted',
                                                                          'notes': 'Retrieve a list of all '
                                                                                   'A+ Content documents '
                                                                                   'assigned to a selling '
                                                                                   'partner. This operation '
                                                                                   'returns only the '
                                                                                   'metadata of the A+ '
                                                                                   'Content documents. Call '
                                                                                   'the `getContentDocument` '
                                                                                   'operation to get the '
                                                                                   'actual contents of the '
                                                                                   'A+ Content documents.'},
 ('seller_api_aplus_content', 'POST /aplus/2020-11-01/contentDocuments'): {'read_only': False,
                                                                           'rate': 10.0,
                                                                           'burst': 10,
                                                                           'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#createContentDocument '
                                                                                           'usage plan',
                                                                           'authority': 'seller',
                                                                           'sensitive_response': False,
                                                                           'response_mode': 'redacted',
                                                                           'readback': {'operation_key': 'GET '
                                                                                                         '/aplus/2020-11-01/contentDocuments/{contentReferenceKey}',
                                                                                        'path_bindings': {'contentReferenceKey': 'response.contentReferenceKey'},
                                                                                        'query_bindings': {'marketplaceId': 'query.marketplaceId',
                                                                                                           'includedDataSet': {'literal': ['CONTENTS',
                                                                                                                                           'METADATA']}}},
                                                                           'notes': 'Create a new A+ Content '
                                                                                    'document.'},
 ('seller_api_aplus_content', 'GET /aplus/2020-11-01/contentDocuments/{contentReferenceKey}'): {'read_only': True,
                                                                                                'rate': 10.0,
                                                                                                'burst': 10,
                                                                                                'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#getContentDocument '
                                                                                                                'usage '
                                                                                                                'plan',
                                                                                                'authority': 'seller',
                                                                                                'sensitive_response': False,
                                                                                                'response_mode': 'redacted',
                                                                                                'notes': 'Retrieve '
                                                                                                         'an '
                                                                                                         'A+ '
                                                                                                         'Content '
                                                                                                         'document, '
                                                                                                         'if '
                                                                                                         'available.'},
 ('seller_api_aplus_content', 'POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}'): {'read_only': False,
                                                                                                 'rate': 10.0,
                                                                                                 'burst': 10,
                                                                                                 'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#updateContentDocument '
                                                                                                                 'usage '
                                                                                                                 'plan',
                                                                                                 'authority': 'seller',
                                                                                                 'sensitive_response': False,
                                                                                                 'response_mode': 'redacted',
                                                                                                 'readback': {'operation_key': 'GET '
                                                                                                                               '/aplus/2020-11-01/contentDocuments/{contentReferenceKey}',
                                                                                                              'path_bindings': {'contentReferenceKey': 'path.contentReferenceKey'},
                                                                                                              'query_bindings': {'marketplaceId': 'query.marketplaceId',
                                                                                                                                 'includedDataSet': {'literal': ['CONTENTS',
                                                                                                                                                                 'METADATA']}}},
                                                                                                 'notes': 'Update '
                                                                                                          'an '
                                                                                                          'existing '
                                                                                                          'A+ '
                                                                                                          'Content '
                                                                                                          'document.'},
 ('seller_api_aplus_content', 'GET /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/asins'): {'read_only': True,
                                                                                                      'rate': 10.0,
                                                                                                      'burst': 10,
                                                                                                      'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#listContentDocumentAsinRelations '
                                                                                                                      'usage '
                                                                                                                      'plan',
                                                                                                      'authority': 'seller',
                                                                                                      'sensitive_response': False,
                                                                                                      'response_mode': 'redacted',
                                                                                                      'notes': 'Retrieve '
                                                                                                               'a '
                                                                                                               'list '
                                                                                                               'of '
                                                                                                               'ASINs '
                                                                                                               'related '
                                                                                                               'to '
                                                                                                               'the '
                                                                                                               'specified '
                                                                                                               'A+ '
                                                                                                               'Content '
                                                                                                               'document, '
                                                                                                               'if '
                                                                                                               'available. '
                                                                                                               'If '
                                                                                                               'you '
                                                                                                               'do '
                                                                                                               'not '
                                                                                                               'include '
                                                                                                               'the '
                                                                                                               '`asinSet` '
                                                                                                               'parameter, '
                                                                                                               'the '
                                                                                                               'operation '
                                                                                                               'returns '
                                                                                                               'all '
                                                                                                               'ASINs '
                                                                                                               'related '
                                                                                                               'to '
                                                                                                               'the '
                                                                                                               'content '
                                                                                                               'document.'},
 ('seller_api_aplus_content', 'POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/asins'): {'read_only': False,
                                                                                                       'rate': 10.0,
                                                                                                       'burst': 10,
                                                                                                       'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#postContentDocumentAsinRelations '
                                                                                                                       'usage '
                                                                                                                       'plan',
                                                                                                       'authority': 'seller',
                                                                                                       'sensitive_response': False,
                                                                                                       'response_mode': 'redacted',
                                                                                                       'readback': {'operation_key': 'GET '
                                                                                                                                     '/aplus/2020-11-01/contentDocuments/{contentReferenceKey}/asins',
                                                                                                                    'path_bindings': {'contentReferenceKey': 'path.contentReferenceKey'},
                                                                                                                    'query_bindings': {'marketplaceId': 'query.marketplaceId'}},
                                                                                                       'notes': 'HIGH-SEVERITY change-control: Replaces '
                                                                                                                'the '
                                                                                                                'complete '
                                                                                                                'ASIN '
                                                                                                                'relation '
                                                                                                                'set; '
                                                                                                                'removed '
                                                                                                                'ASINs '
                                                                                                                'have '
                                                                                                                'their '
                                                                                                                'content '
                                                                                                                'suspended.'},
 ('seller_api_aplus_content', 'POST /aplus/2020-11-01/contentAsinValidations'): {'read_only': True,
                                                                                 'rate': 10.0,
                                                                                 'burst': 10,
                                                                                 'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#validateContentDocumentAsinRelations '
                                                                                                 'usage plan',
                                                                                 'authority': 'seller',
                                                                                 'sensitive_response': False,
                                                                                 'response_mode': 'redacted',
                                                                                 'notes': 'Checks if the A+ '
                                                                                          'Content document '
                                                                                          'is valid for use '
                                                                                          'on a set of '
                                                                                          'ASINs.'},
 ('seller_api_aplus_content', 'GET /aplus/2020-11-01/contentPublishRecords'): {'read_only': True,
                                                                               'rate': 10.0,
                                                                               'burst': 10,
                                                                               'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#searchContentPublishRecords '
                                                                                               'usage plan',
                                                                               'authority': 'seller',
                                                                               'sensitive_response': False,
                                                                               'response_mode': 'redacted',
                                                                               'notes': 'Searches for A+ '
                                                                                        'Content publishing '
                                                                                        'records, if '
                                                                                        'available.'},
 ('seller_api_aplus_content', 'POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/approvalSubmissions'): {'read_only': False,
                                                                                                                     'rate': 10.0,
                                                                                                                     'burst': 10,
                                                                                                                     'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#postContentDocumentApprovalSubmission '
                                                                                                                                     'usage '
                                                                                                                                     'plan',
                                                                                                                     'authority': 'seller',
                                                                                                                     'sensitive_response': False,
                                                                                                                     'response_mode': 'redacted',
                                                                                                                     'readback': {'operation_key': 'GET '
                                                                                                                                                   '/aplus/2020-11-01/contentDocuments/{contentReferenceKey}',
                                                                                                                                  'path_bindings': {'contentReferenceKey': 'path.contentReferenceKey'},
                                                                                                                                  'query_bindings': {'marketplaceId': 'query.marketplaceId',
                                                                                                                                                     'includedDataSet': {'literal': ['CONTENTS',
                                                                                                                                                                                     'METADATA']}}},
                                                                                                                     'notes': 'Submission '
                                                                                                                              'is '
                                                                                                                              'asynchronous '
                                                                                                                              'review/publishing, '
                                                                                                                              'not '
                                                                                                                              'immediate '
                                                                                                                              'approval '
                                                                                                                              'or '
                                                                                                                              'publication.'},
 ('seller_api_aplus_content', 'POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/suspendSubmissions'): {'read_only': False,
                                                                                                                    'rate': 10.0,
                                                                                                                    'burst': 10,
                                                                                                                    'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#postContentDocumentSuspendSubmission '
                                                                                                                                    'usage '
                                                                                                                                    'plan',
                                                                                                                    'authority': 'seller',
                                                                                                                    'sensitive_response': False,
                                                                                                                    'response_mode': 'redacted',
                                                                                                                    'readback': {'operation_key': 'GET '
                                                                                                                                                  '/aplus/2020-11-01/contentDocuments/{contentReferenceKey}',
                                                                                                                                 'path_bindings': {'contentReferenceKey': 'path.contentReferenceKey'},
                                                                                                                                 'query_bindings': {'marketplaceId': 'query.marketplaceId',
                                                                                                                                                    'includedDataSet': {'literal': ['CONTENTS',
                                                                                                                                                                                    'METADATA']}}},
                                                                                                                    'notes': 'Requests '
                                                                                                                             'suspension '
                                                                                                                             'without '
                                                                                                                             'deleting '
                                                                                                                             'content '
                                                                                                                             'or '
                                                                                                                             'ASIN '
                                                                                                                             'relations.'},
 ('seller_api_aplus_content', 'POST /aplus/2020-11-01/media'): {'read_only': False,
                                                                'rate': 10.0,
                                                                'burst': 10,
                                                                'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#createMedia '
                                                                                'usage plan',
                                                                'authority': 'seller',
                                                                'sensitive_response': True,
                                                                'response_mode': 'redacted',
                                                                'readback': {'operation_key': 'GET '
                                                                                              '/aplus/2020-11-01/media/{mediaId}',
                                                                             'path_bindings': {'mediaId': 'response.mediaId'},
                                                                             'query_bindings': {}},
                                                                'notes': 'Create a media asset record. The '
                                                                         '`mediaType` field determines the '
                                                                         'type of asset to create.'},
 ('seller_api_aplus_content', 'GET /aplus/2020-11-01/media/{mediaId}'): {'read_only': True,
                                                                         'rate': 10.0,
                                                                         'burst': 10,
                                                                         'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#getMedia '
                                                                                         'usage plan',
                                                                         'authority': 'seller',
                                                                         'sensitive_response': True,
                                                                         'response_mode': 'redacted',
                                                                         'notes': 'Retrieve media metadata '
                                                                                  'and related media for a '
                                                                                  'given media ID. The '
                                                                                  'response uses the unified '
                                                                                  'Media shape. Related '
                                                                                  'media associations are '
                                                                                  'also included in the '
                                                                                  'response.'},
 ('seller_api_aplus_content', 'PATCH /aplus/2020-11-01/media/{mediaId}'): {'read_only': False,
                                                                           'rate': 10.0,
                                                                           'burst': 10,
                                                                           'quota_source': 'docs/references/official_models/aplus-content-api-model/aplusContent_2020-11-01.json#updateMedia '
                                                                                           'usage plan',
                                                                           'authority': 'seller',
                                                                           'sensitive_response': True,
                                                                           'response_mode': 'redacted',
                                                                           'readback': {'operation_key': 'GET '
                                                                                                         '/aplus/2020-11-01/media/{mediaId}',
                                                                                        'path_bindings': {'mediaId': 'path.mediaId'},
                                                                                        'query_bindings': {}},
                                                                           'notes': 'Readback must compare '
                                                                                    'requested '
                                                                                    'title/descriptions and '
                                                                                    'associatedMediaId '
                                                                                    'pairing when supplied.'},
 ('seller_api_catalog_items', 'GET /catalog/2022-04-01/items'): {'read_only': True,
                                                                 'rate': 2.0,
                                                                 'burst': 2,
                                                                 'quota_source': 'docs/references/official_models/catalog-items-api-model/catalogItems_2022-04-01.json#searchCatalogItems '
                                                                                 'usage plan',
                                                                 'authority': 'seller',
                                                                 'sensitive_response': False,
                                                                 'response_mode': 'redacted',
                                                                 'notes': 'Search for a list of Amazon '
                                                                          'catalog items and item-related '
                                                                          'information. You can search by '
                                                                          'identifier or by keywords.'},
 ('seller_api_catalog_items', 'GET /catalog/2022-04-01/items/{asin}'): {'read_only': True,
                                                                        'rate': 2.0,
                                                                        'burst': 2,
                                                                        'quota_source': 'docs/references/official_models/catalog-items-api-model/catalogItems_2022-04-01.json#getCatalogItem '
                                                                                        'usage plan',
                                                                        'authority': 'seller',
                                                                        'sensitive_response': False,
                                                                        'response_mode': 'redacted',
                                                                        'notes': 'Retrieves details for an item in the Amazon catalog.'},
 ('seller_api_customer_feedback', 'GET /customerFeedback/2024-06-01/items/{asin}/reviews/topics'): {'read_only': True,
                                                                                                    'rate': 0.1,
                                                                                                    'burst': 1,
                                                                                                    'quota_source': 'docs/references/official_models/customer-feedback-api-model/customerFeedback_2024-06-01.json#getItemReviewTopics '
                                                                                                                    '(no '
                                                                                                                    'pinned '
                                                                                                                    'usage '
                                                                                                                    'plan; '
                                                                                                                    'conservative '
                                                                                                                    'local '
                                                                                                                    'limit)',
                                                                                                    'authority': 'seller',
                                                                                                    'sensitive_response': False,
                                                                                                    'response_mode': 'redacted',
                                                                                                    'notes': 'Retrieve '
                                                                                                             'an '
                                                                                                             "item's "
                                                                                                             'ten '
                                                                                                             'most '
                                                                                                             'positive '
                                                                                                             'and '
                                                                                                             'ten '
                                                                                                             'most '
                                                                                                             'negative '
                                                                                                             'review '
                                                                                                             'topics.'},
 ('seller_api_customer_feedback', 'GET /customerFeedback/2024-06-01/items/{asin}/browseNode'): {'read_only': True,
                                                                                                'rate': 0.1,
                                                                                                'burst': 1,
                                                                                                'quota_source': 'docs/references/official_models/customer-feedback-api-model/customerFeedback_2024-06-01.json#getItemBrowseNode '
                                                                                                                '(no '
                                                                                                                'pinned '
                                                                                                                'usage '
                                                                                                                'plan; '
                                                                                                                'conservative '
                                                                                                                'local '
                                                                                                                'limit)',
                                                                                                'authority': 'seller',
                                                                                                'sensitive_response': False,
                                                                                                'response_mode': 'redacted',
                                                                                                'notes': 'This '
                                                                                                         'API '
                                                                                                         'returns '
                                                                                                         'the '
                                                                                                         'associated '
                                                                                                         'browse '
                                                                                                         'node '
                                                                                                         'of '
                                                                                                         'the '
                                                                                                         'requested '
                                                                                                         'ASIN. '
                                                                                                         'A '
                                                                                                         'browse '
                                                                                                         'node '
                                                                                                         'is '
                                                                                                         'a '
                                                                                                         'location '
                                                                                                         'in '
                                                                                                         'a '
                                                                                                         'browse '
                                                                                                         'tree '
                                                                                                         'that '
                                                                                                         'is '
                                                                                                         'used '
                                                                                                         'for '
                                                                                                         'navigation, '
                                                                                                         'product '
                                                                                                         'classification, '
                                                                                                         'and '
                                                                                                         'website '
                                                                                                         'content '
                                                                                                         'on '
                                                                                                         'the '
                                                                                                         'Amazon '
                                                                                                         'retail '
                                                                                                         'website.'},
 ('seller_api_customer_feedback', 'GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/reviews/topics'): {'read_only': True,
                                                                                                                  'rate': 0.1,
                                                                                                                  'burst': 1,
                                                                                                                  'quota_source': 'docs/references/official_models/customer-feedback-api-model/customerFeedback_2024-06-01.json#getBrowseNodeReviewTopics '
                                                                                                                                  '(no '
                                                                                                                                  'pinned '
                                                                                                                                  'usage '
                                                                                                                                  'plan; '
                                                                                                                                  'conservative '
                                                                                                                                  'local '
                                                                                                                                  'limit)',
                                                                                                                  'authority': 'seller',
                                                                                                                  'sensitive_response': False,
                                                                                                                  'response_mode': 'redacted',
                                                                                                                  'notes': 'Retrieve '
                                                                                                                           'a '
                                                                                                                           'browse '
                                                                                                                           "node's "
                                                                                                                           'ten '
                                                                                                                           'most '
                                                                                                                           'positive '
                                                                                                                           'and '
                                                                                                                           'ten '
                                                                                                                           'most '
                                                                                                                           'negative '
                                                                                                                           'review '
                                                                                                                           'topics.'},
 ('seller_api_customer_feedback', 'GET /customerFeedback/2024-06-01/items/{asin}/reviews/trends'): {'read_only': True,
                                                                                                    'rate': 0.1,
                                                                                                    'burst': 1,
                                                                                                    'quota_source': 'docs/references/official_models/customer-feedback-api-model/customerFeedback_2024-06-01.json#getItemReviewTrends '
                                                                                                                    '(no '
                                                                                                                    'pinned '
                                                                                                                    'usage '
                                                                                                                    'plan; '
                                                                                                                    'conservative '
                                                                                                                    'local '
                                                                                                                    'limit)',
                                                                                                    'authority': 'seller',
                                                                                                    'sensitive_response': False,
                                                                                                    'response_mode': 'redacted',
                                                                                                    'notes': 'Retrieve '
                                                                                                             'an '
                                                                                                             "item's "
                                                                                                             'positive '
                                                                                                             'and '
                                                                                                             'negative '
                                                                                                             'review '
                                                                                                             'trends '
                                                                                                             'for '
                                                                                                             'the '
                                                                                                             'past '
                                                                                                             'six '
                                                                                                             'months.'},
 ('seller_api_customer_feedback', 'GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/reviews/trends'): {'read_only': True,
                                                                                                                  'rate': 0.1,
                                                                                                                  'burst': 1,
                                                                                                                  'quota_source': 'docs/references/official_models/customer-feedback-api-model/customerFeedback_2024-06-01.json#getBrowseNodeReviewTrends '
                                                                                                                                  '(no '
                                                                                                                                  'pinned '
                                                                                                                                  'usage '
                                                                                                                                  'plan; '
                                                                                                                                  'conservative '
                                                                                                                                  'local '
                                                                                                                                  'limit)',
                                                                                                                  'authority': 'seller',
                                                                                                                  'sensitive_response': False,
                                                                                                                  'response_mode': 'redacted',
                                                                                                                  'notes': 'Retrieve '
                                                                                                                           'the '
                                                                                                                           'positive '
                                                                                                                           'and '
                                                                                                                           'negative '
                                                                                                                           'review '
                                                                                                                           'trends '
                                                                                                                           'of '
                                                                                                                           'items '
                                                                                                                           'in '
                                                                                                                           'a '
                                                                                                                           'browse '
                                                                                                                           'node '
                                                                                                                           'for '
                                                                                                                           'the '
                                                                                                                           'past '
                                                                                                                           'six '
                                                                                                                           'months.'},
 ('seller_api_customer_feedback', 'GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/returns/topics'): {'read_only': True,
                                                                                                                  'rate': 0.1,
                                                                                                                  'burst': 1,
                                                                                                                  'quota_source': 'docs/references/official_models/customer-feedback-api-model/customerFeedback_2024-06-01.json#getBrowseNodeReturnTopics '
                                                                                                                                  '(no '
                                                                                                                                  'pinned '
                                                                                                                                  'usage '
                                                                                                                                  'plan; '
                                                                                                                                  'conservative '
                                                                                                                                  'local '
                                                                                                                                  'limit)',
                                                                                                                  'authority': 'seller',
                                                                                                                  'sensitive_response': False,
                                                                                                                  'response_mode': 'redacted',
                                                                                                                  'notes': 'Retrieve '
                                                                                                                           'the '
                                                                                                                           'topics '
                                                                                                                           'that '
                                                                                                                           'customers '
                                                                                                                           'mention '
                                                                                                                           'when '
                                                                                                                           'they '
                                                                                                                           'return '
                                                                                                                           'items '
                                                                                                                           'in '
                                                                                                                           'a '
                                                                                                                           'browse '
                                                                                                                           'node.'},
 ('seller_api_customer_feedback', 'GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/returns/trends'): {'read_only': True,
                                                                                                                  'rate': 0.1,
                                                                                                                  'burst': 1,
                                                                                                                  'quota_source': 'docs/references/official_models/customer-feedback-api-model/customerFeedback_2024-06-01.json#getBrowseNodeReturnTrends '
                                                                                                                                  '(no '
                                                                                                                                  'pinned '
                                                                                                                                  'usage '
                                                                                                                                  'plan; '
                                                                                                                                  'conservative '
                                                                                                                                  'local '
                                                                                                                                  'limit)',
                                                                                                                  'authority': 'seller',
                                                                                                                  'sensitive_response': False,
                                                                                                                  'response_mode': 'redacted',
                                                                                                                  'notes': 'Retrieve '
                                                                                                                           'the '
                                                                                                                           'trends '
                                                                                                                           'of '
                                                                                                                           'topics '
                                                                                                                           'that '
                                                                                                                           'customers '
                                                                                                                           'mention '
                                                                                                                           'when '
                                                                                                                           'they '
                                                                                                                           'return '
                                                                                                                           'items '
                                                                                                                           'in '
                                                                                                                           'a '
                                                                                                                           'browse '
                                                                                                                           'node.'},
 ('seller_api_feeds', 'GET /feeds/2021-06-30/feeds'): {'read_only': True,
                                                       'rate': 0.0222,
                                                       'burst': 10,
                                                       'quota_source': 'docs/references/official_models/feeds-api-model/feeds_2021-06-30.json#getFeeds '
                                                                       'usage plan',
                                                       'authority': 'seller',
                                                       'sensitive_response': False,
                                                       'response_mode': 'redacted',
                                                       'notes': 'Returns feed details for the feeds that '
                                                                'match the filters that you specify. Either '
                                                                'feedTypes or nextToken is required; a call '
                                                                'with neither is rejected before it reaches '
                                                                'Amazon, and a nextToken page must carry no '
                                                                'other query parameter.'},
 ('seller_api_feeds', 'POST /feeds/2021-06-30/feeds'): {'read_only': False,
                                                        'rate': 0.0083,
                                                        'burst': 15,
                                                        'quota_source': 'docs/references/official_models/feeds-api-model/feeds_2021-06-30.json#createFeed '
                                                                        'usage plan',
                                                        'authority': 'seller',
                                                        'sensitive_response': False,
                                                        'response_mode': 'redacted',
                                                        'readback': {'operation_key': 'GET '
                                                                                      '/feeds/2021-06-30/feeds/{feedId}',
                                                                     'path_bindings': {'feedId': 'response.feedId'},
                                                                     'query_bindings': {}},
                                                        'notes': 'Input document must already be uploaded '
                                                                 'and belong to the authorized seller. '
                                                                 'Accepted feedId is not processing '
                                                                 'success.'},
 ('seller_api_feeds', 'DELETE /feeds/2021-06-30/feeds/{feedId}'): {'read_only': False,
                                                                   'rate': 2.0,
                                                                   'burst': 15,
                                                                   'quota_source': 'docs/references/official_models/feeds-api-model/feeds_2021-06-30.json#cancelFeed '
                                                                                   'usage plan',
                                                                   'authority': 'seller',
                                                                   'sensitive_response': False,
                                                                   'response_mode': 'redacted',
                                                                   'readback': {'operation_key': 'GET '
                                                                                                 '/feeds/2021-06-30/feeds/{feedId}',
                                                                                'path_bindings': {'feedId': 'path.feedId'},
                                                                                'query_bindings': {}},
                                                                   'notes': 'Cancels the feed that you '
                                                                            'specify. Only feeds with '
                                                                            '`processingStatus=IN_QUEUE` can '
                                                                            'be cancelled. Cancelled feeds '
                                                                            'are returned in subsequent '
                                                                            'calls to the '
                                                                            '[`getFeed`](https://developer-docs.amazon.com/sp-api/reference/getfeed) '
                                                                            'and '
                                                                            '[`getFeeds`](https://developer-docs.amazon.com/sp-api/reference/getfeeds) '
                                                                            'operations.'},
 ('seller_api_feeds', 'GET /feeds/2021-06-30/feeds/{feedId}'): {'read_only': True,
                                                                'rate': 2.0,
                                                                'burst': 15,
                                                                'quota_source': 'docs/references/official_models/feeds-api-model/feeds_2021-06-30.json#getFeed '
                                                                                'usage plan',
                                                                'authority': 'seller',
                                                                'sensitive_response': False,
                                                                'response_mode': 'redacted',
                                                                'notes': 'Returns feed details (including '
                                                                         'the `feedDocumentId`, if '
                                                                         'available) for the feed that you '
                                                                         'specify.'},
 ('seller_api_feeds', 'POST /feeds/2021-06-30/documents'): {'read_only': False,
                                                            'rate': 0.5,
                                                            'burst': 15,
                                                            'quota_source': 'docs/references/official_models/feeds-api-model/feeds_2021-06-30.json#createFeedDocument '
                                                                            'usage plan',
                                                            'authority': 'seller',
                                                            'sensitive_response': True,
                                                            'response_mode': 'redacted',
                                                            'notes': 'Presigned upload URL is a bearer '
                                                                     'capability: retain internally; expose '
                                                                     'only redacted document metadata. No '
                                                                     'upload is performed by this operation. '
                                                                     'No exact bound readback: retain '
                                                                     'receipt for manual reconciliation; '
                                                                     'never replay an uncertain write.'},
 ('seller_api_feeds', 'GET /feeds/2021-06-30/documents/{feedDocumentId}'): {'read_only': True,
                                                                            'rate': 0.0222,
                                                                            'burst': 10,
                                                                            'quota_source': 'docs/references/official_models/feeds-api-model/feeds_2021-06-30.json#getFeedDocument '
                                                                                            'usage plan',
                                                                            'authority': 'seller',
                                                                            'sensitive_response': True,
                                                                            'response_mode': 'redacted',
                                                                            'notes': 'Presigned document '
                                                                                     'download URL must '
                                                                                     'remain internal; any '
                                                                                     'download requires '
                                                                                     'bounded, allowlisted '
                                                                                     'document handling.'},
 ('seller_api_listings_items', 'DELETE /listings/2021-08-01/items/{sellerId}/{sku}'): {'read_only': False,
                                                                                       'rate': 5.0,
                                                                                       'burst': 5,
                                                                                       'quota_source': 'docs/references/official_models/listings-items-api-model/listingsItems_2021-08-01.json#deleteListingsItem '
                                                                                                       'usage '
                                                                                                       'plan',
                                                                                       'authority': 'seller',
                                                                                       'sensitive_response': False,
                                                                                       'response_mode': 'redacted',
                                                                                       'readback': {'operation_key': 'GET '
                                                                                                                     '/listings/2021-08-01/items/{sellerId}/{sku}',
                                                                                                    'path_bindings': {'sellerId': 'path.sellerId',
                                                                                                                      'sku': 'path.sku'},
                                                                                                    'query_bindings': {'marketplaceIds': 'query.marketplaceIds'}},
                                                                                       'notes': 'Submission '
                                                                                                'acceptance '
                                                                                                'is not '
                                                                                                'deletion '
                                                                                                'completion; '
                                                                                                'reconcile '
                                                                                                'listing '
                                                                                                'absence and '
                                                                                                'marketplace '
                                                                                                'scope.'},
 ('seller_api_listings_items', 'GET /listings/2021-08-01/items/{sellerId}/{sku}'): {'read_only': True,
                                                                                    'rate': 5.0,
                                                                                    'burst': 10,
                                                                                    'quota_source': 'docs/references/official_models/listings-items-api-model/listingsItems_2021-08-01.json#getListingsItem '
                                                                                                    'usage '
                                                                                                    'plan',
                                                                                    'authority': 'seller',
                                                                                    'sensitive_response': False,
                                                                                    'response_mode': 'redacted',
                                                                                    'notes': 'Returns '
                                                                                             'details about '
                                                                                             'a listings '
                                                                                             'item for a '
                                                                                             'selling '
                                                                                             'partner.'},
 ('seller_api_listings_items', 'PATCH /listings/2021-08-01/items/{sellerId}/{sku}'): {'read_only': False,
                                                                                      'rate': 5.0,
                                                                                      'burst': 5,
                                                                                      'quota_source': 'docs/references/official_models/listings-items-api-model/listingsItems_2021-08-01.json#patchListingsItem '
                                                                                                      'usage '
                                                                                                      'plan',
                                                                                      'authority': 'seller',
                                                                                      'sensitive_response': False,
                                                                                      'response_mode': 'redacted',
                                                                                      'readback': {'operation_key': 'GET '
                                                                                                                    '/listings/2021-08-01/items/{sellerId}/{sku}',
                                                                                                   'path_bindings': {'sellerId': 'path.sellerId',
                                                                                                                     'sku': 'path.sku'},
                                                                                                   'query_bindings': {'marketplaceIds': 'query.marketplaceIds'}},
                                                                                      'notes': 'Submission '
                                                                                               'acceptance '
                                                                                               'is not '
                                                                                               'listing '
                                                                                               'completion. '
                                                                                               'Only '
                                                                                               'top-level '
                                                                                               'attributes '
                                                                                               'support '
                                                                                               'patches.'},
 ('seller_api_listings_items', 'PUT /listings/2021-08-01/items/{sellerId}/{sku}'): {'read_only': False,
                                                                                    'rate': 5.0,
                                                                                    'burst': 10,
                                                                                    'quota_source': 'docs/references/official_models/listings-items-api-model/listingsItems_2021-08-01.json#putListingsItem '
                                                                                                    'usage '
                                                                                                    'plan',
                                                                                    'authority': 'seller',
                                                                                    'sensitive_response': False,
                                                                                    'response_mode': 'redacted',
                                                                                    'readback': {'operation_key': 'GET '
                                                                                                                  '/listings/2021-08-01/items/{sellerId}/{sku}',
                                                                                                 'path_bindings': {'sellerId': 'path.sellerId',
                                                                                                                   'sku': 'path.sku'},
                                                                                                 'query_bindings': {'marketplaceIds': 'query.marketplaceIds'}},
                                                                                    'notes': 'Creates or '
                                                                                             'fully updates '
                                                                                             'the listing. '
                                                                                             'Submission '
                                                                                             'acceptance is '
                                                                                             'not listing '
                                                                                             'completion.'},
 ('seller_api_listings_items', 'GET /listings/2021-08-01/items/{sellerId}'): {'read_only': True,
                                                                              'rate': 5.0,
                                                                              'burst': 5,
                                                                              'quota_source': 'docs/references/official_models/listings-items-api-model/listingsItems_2021-08-01.json#searchListingsItems '
                                                                                              'usage plan',
                                                                              'authority': 'seller',
                                                                              'sensitive_response': False,
                                                                              'response_mode': 'redacted',
                                                                              'notes': 'Search for and '
                                                                                       'return a list of '
                                                                                       'selling partner '
                                                                                       'listings items and '
                                                                                       'their respective '
                                                                                       'details.'},
 ('seller_api_listings_restrictions', 'GET /listings/2021-08-01/restrictions'): {'read_only': True,
                                                                                 'rate': 5.0,
                                                                                 'burst': 10,
                                                                                 'quota_source': 'docs/references/official_models/listings-restrictions-api-model/listingsRestrictions_2021-08-01.json#getListingsRestrictions '
                                                                                                 'usage plan',
                                                                                 'authority': 'seller',
                                                                                 'sensitive_response': False,
                                                                                 'response_mode': 'redacted',
                                                                                 'notes': 'Returns listing '
                                                                                          'restrictions for '
                                                                                          'an item in the '
                                                                                          'Amazon Catalog. '},
 ('seller_api_orders', 'POST /orders/v0/orders/{orderId}/shipment'): {'read_only': False,
                                                                      'rate': 5.0,
                                                                      'burst': 15,
                                                                      'quota_source': 'docs/references/official_models/orders-api-model/ordersV0.json#updateShipmentStatus '
                                                                                      'usage plan',
                                                                      'authority': 'seller',
                                                                      'sensitive_response': False,
                                                                      'response_mode': 'redacted',
                                                                      'readback': {'operation_key': 'GET '
                                                                                                    '/orders/2026-01-01/orders/{orderId}',
                                                                                   'path_bindings': {'orderId': 'path.orderId'},
                                                                                   'query_bindings': {}},
                                                                      'notes': 'Order status is '
                                                                               'observational readback; '
                                                                               'compare requested shipment '
                                                                               'state before completion.'},
 ('seller_api_orders', 'GET /orders/v0/orders/{orderId}/regulatedInfo'): {'read_only': True,
                                                                          'rate': 0.5,
                                                                          'burst': 30,
                                                                          'quota_source': 'docs/references/official_models/orders-api-model/ordersV0.json#getOrderRegulatedInfo '
                                                                                          'usage plan',
                                                                          'authority': 'seller',
                                                                          'sensitive_response': True,
                                                                          'response_mode': 'redacted',
                                                                          'notes': 'Regulated fields can '
                                                                                   'contain personal and '
                                                                                   'medical information; '
                                                                                   'restricted-data '
                                                                                   'authorization and '
                                                                                   'response minimization '
                                                                                   'are required.'},
 ('seller_api_orders', 'GET /orders/v0/orders/{orderId}/address'): {'read_only': True,
                                                                    'rate': 0.5,
                                                                    'burst': 30,
                                                                    'quota_source': 'docs/references/official_models/orders-api-model/ordersV0.json#getOrderAddress '
                                                                                    'usage plan',
                                                                    'authority': 'seller',
                                                                    'sensitive_response': True,
                                                                    'response_mode': 'redacted',
                                                                    'notes': '329 group B: buyer shipping address. '
                                                                             'Restricted-data token required per call, '
                                                                             'no plain-token fallback; response goes only '
                                                                             'to the authorized company session and is '
                                                                             'never persisted. Orders v0 retires 27 Mar '
                                                                             '2027 and no verified 2026 equivalent exists; '
                                                                             'live use needs the app PII access the app '
                                                                             'does not yet have, so live calls fail closed '
                                                                             'until Amazon grants it.'},
 ('seller_api_orders', 'GET /orders/v0/orders/{orderId}/buyerInfo'): {'read_only': True,
                                                                      'rate': 0.5,
                                                                      'burst': 30,
                                                                      'quota_source': 'docs/references/official_models/orders-api-model/ordersV0.json#getOrderBuyerInfo '
                                                                                      'usage plan',
                                                                      'authority': 'seller',
                                                                      'sensitive_response': True,
                                                                      'response_mode': 'redacted',
                                                                      'notes': '329 group B: buyer info. Restricted-data '
                                                                               'token required per call, no plain-token '
                                                                               'fallback; response goes only to the '
                                                                               'authorized company session and is never '
                                                                               'persisted. Orders v0 retires 27 Mar 2027; '
                                                                               'live use needs app PII access, so live '
                                                                               'calls fail closed until Amazon grants it.'},
 ('seller_api_orders', 'GET /orders/v0/orders/{orderId}/orderItems'): {'read_only': True,
                                                                       'rate': 0.5,
                                                                       'burst': 30,
                                                                       'quota_source': 'docs/references/official_models/orders-api-model/ordersV0.json#getOrderItems '
                                                                                       'usage plan',
                                                                       'authority': 'seller',
                                                                       'sensitive_response': True,
                                                                       'response_mode': 'redacted',
                                                                       'notes': '329 group B: order items (no buyer PII in '
                                                                                'this read itself, but the same restricted '
                                                                                'family as its buyerInfo sibling, so it '
                                                                                'rides the same RDT grant rule). Orders v0 '
                                                                                'retires 27 Mar 2027; live use needs app PII '
                                                                                'access for the sibling reads.'},
 ('seller_api_orders', 'GET /orders/v0/orders/{orderId}/orderItems/buyerInfo'): {'read_only': True,
                                                                                 'rate': 0.5,
                                                                                 'burst': 30,
                                                                                 'quota_source': 'docs/references/official_models/orders-api-model/ordersV0.json#getOrderItemsBuyerInfo '
                                                                                                 'usage plan',
                                                                                 'authority': 'seller',
                                                                                 'sensitive_response': True,
                                                                                 'response_mode': 'redacted',
                                                                                 'notes': '329 group B: per-item buyer info. '
                                                                                          'Restricted-data token required '
                                                                                          'per call, no plain-token '
                                                                                          'fallback; response goes only to '
                                                                                          'the authorized company session '
                                                                                          'and is never persisted. Orders '
                                                                                          'v0 retires 27 Mar 2027; live use '
                                                                                          'needs app PII access, so live '
                                                                                          'calls fail closed until Amazon '
                                                                                          'grants it.'},
 ('seller_api_orders', 'PATCH /orders/v0/orders/{orderId}/regulatedInfo'): {'read_only': False,
                                                                            'rate': 0.5,
                                                                            'burst': 30,
                                                                            'quota_source': 'docs/references/official_models/orders-api-model/ordersV0.json#updateVerificationStatus '
                                                                                            'usage plan',
                                                                            'authority': 'seller',
                                                                            'sensitive_response': False,
                                                                            'response_mode': 'redacted',
                                                                            'readback': {'operation_key': 'GET '
                                                                                                          '/orders/v0/orders/{orderId}/regulatedInfo',
                                                                                         'path_bindings': {'orderId': 'path.orderId'},
                                                                                         'query_bindings': {}},
                                                                            'notes': 'Updates (approves or '
                                                                                     'rejects) the '
                                                                                     'verification status of '
                                                                                     'an order containing '
                                                                                     'regulated products.'},
 ('seller_api_orders', 'POST /orders/v0/orders/{orderId}/shipmentConfirmation'): {'read_only': False,
                                                                                  'rate': 2.0,
                                                                                  'burst': 10,
                                                                                  'quota_source': 'docs/references/official_models/orders-api-model/ordersV0.json#confirmShipment '
                                                                                                  'usage '
                                                                                                  'plan',
                                                                                  'authority': 'seller',
                                                                                  'sensitive_response': False,
                                                                                  'response_mode': 'redacted',
                                                                                  'readback': {'operation_key': 'GET '
                                                                                                                '/orders/2026-01-01/orders/{orderId}',
                                                                                               'path_bindings': {'orderId': 'path.orderId'},
                                                                                               'query_bindings': {}},
                                                                                  'notes': 'Shipment status '
                                                                                           'readback does '
                                                                                           'not prove every '
                                                                                           'tracking field; '
                                                                                           'retain receipt '
                                                                                           'for '
                                                                                           'reconciliation '
                                                                                           'of details.'},
 ('seller_api_orders', 'GET /orders/2026-01-01/orders'): {'read_only': True,
                                                          'rate': 0.0056,
                                                          'burst': 20,
                                                          'quota_source': 'docs/references/official_models/orders-api-model/orders_2026-01-01.json#searchOrders '
                                                                          'usage plan',
                                                          'authority': 'seller',
                                                          'sensitive_response': True,
                                                          'response_mode': 'redacted',
                                                          'notes': 'Order datasets can contain buyer and '
                                                                   'delivery information; enforce authorized '
                                                                   'dataset access and redact personal '
                                                                   'fields.'},
 ('seller_api_orders', 'GET /orders/2026-01-01/orders/{orderId}'): {'read_only': True,
                                                                    'rate': 0.5,
                                                                    'burst': 30,
                                                                    'quota_source': 'docs/references/official_models/orders-api-model/orders_2026-01-01.json#getOrder '
                                                                                    'usage plan',
                                                                    'authority': 'seller',
                                                                    'sensitive_response': True,
                                                                    'response_mode': 'redacted',
                                                                    'notes': 'Order datasets can contain '
                                                                             'buyer and delivery '
                                                                             'information; enforce '
                                                                             'authorized dataset access and '
                                                                             'redact personal fields.'},
 ('seller_api_product_fees', 'POST /products/fees/v0/listings/{SellerSKU}/feesEstimate'): {'read_only': True,
                                                                                           'rate': 1.0,
                                                                                           'burst': 2,
                                                                                           'quota_source': 'docs/references/official_models/product-fees-api-model/productFeesV0.json#getMyFeesEstimateForSKU '
                                                                                                           'usage '
                                                                                                           'plan',
                                                                                           'authority': 'seller',
                                                                                           'sensitive_response': False,
                                                                                           'response_mode': 'redacted',
                                                                                           'notes': 'Returns '
                                                                                                    'the '
                                                                                                    'estimated '
                                                                                                    'fees '
                                                                                                    'for the '
                                                                                                    'item '
                                                                                                    'indicated '
                                                                                                    'by the '
                                                                                                    'specified '
                                                                                                    'seller '
                                                                                                    'SKU in '
                                                                                                    'the '
                                                                                                    'marketplace '
                                                                                                    'specified '
                                                                                                    'in the '
                                                                                                    'request '
                                                                                                    'body.'},
 ('seller_api_product_fees', 'POST /products/fees/v0/items/{Asin}/feesEstimate'): {'read_only': True,
                                                                                       'rate': 1.0,
                                                                                       'burst': 2,
                                                                                       'quota_source': 'docs/references/official_models/product-fees-api-model/productFeesV0.json#getMyFeesEstimateForASIN '
                                                                                                       'usage plan',
                                                                                       'authority': 'seller',
                                                                                       'sensitive_response': False,
                                                                                       'response_mode': 'redacted',
                                                                                       'notes': 'Returns the estimated fees '
                                                                                                'for the item indicated by '
                                                                                                'the specified ASIN in the '
                                                                                                'marketplace specified in '
                                                                                                'the request body.'},
 ('seller_api_product_fees', 'POST /products/fees/v0/feesEstimate'): {'read_only': True,
                                                                      'rate': 0.5,
                                                                      'burst': 1,
                                                                      'quota_source': 'docs/references/official_models/product-fees-api-model/productFeesV0.json#getMyFeesEstimates '
                                                                                      'usage plan',
                                                                      'authority': 'seller',
                                                                      'sensitive_response': False,
                                                                      'response_mode': 'redacted',
                                                                      'notes': 'Returns the estimated fees '
                                                                               'for a list of products.'},
 ('seller_api_product_pricing', 'GET /products/pricing/v0/price'): {'read_only': True,
                                                                    'rate': 0.5,
                                                                    'burst': 1,
                                                                    'quota_source': 'docs/references/official_models/product-pricing-api-model/productPricingV0.json#getPricing '
                                                                                    'usage plan',
                                                                    'authority': 'seller',
                                                                    'sensitive_response': False,
                                                                    'response_mode': 'redacted',
                                                                    'notes': 'Returns pricing information '
                                                                             "for a seller's offer listings "
                                                                             'based on seller SKU or ASIN.'},
 ('seller_api_product_pricing', 'GET /products/pricing/v0/competitivePrice'): {'read_only': True,
                                                                               'rate': 0.5,
                                                                               'burst': 1,
                                                                               'quota_source': 'docs/references/official_models/product-pricing-api-model/productPricingV0.json#getCompetitivePricing '
                                                                                               'usage plan',
                                                                               'authority': 'seller',
                                                                               'sensitive_response': False,
                                                                               'response_mode': 'redacted',
                                                                               'notes': 'Returns competitive '
                                                                                        'pricing information '
                                                                                        "for a seller's "
                                                                                        'offer listings '
                                                                                        'based on seller SKU '
                                                                                        'or ASIN.'},
 ('seller_api_product_pricing', 'GET /products/pricing/v0/listings/{SellerSKU}/offers'): {'read_only': True,
                                                                                          'rate': 1.0,
                                                                                          'burst': 2,
                                                                                          'quota_source': 'docs/references/official_models/product-pricing-api-model/productPricingV0.json#getListingOffers '
                                                                                                          'usage '
                                                                                                          'plan',
                                                                                          'authority': 'seller',
                                                                                          'sensitive_response': False,
                                                                                          'response_mode': 'redacted',
                                                                                          'notes': 'Returns '
                                                                                                   'the '
                                                                                                   'lowest '
                                                                                                   'priced '
                                                                                                   'offers '
                                                                                                   'for a '
                                                                                                   'single '
                                                                                                   'SKU '
                                                                                                   'listing.'},
 ('seller_api_product_pricing', 'POST /batches/products/pricing/v0/itemOffers'): {'read_only': True,
                                                                                  'rate': 0.1,
                                                                                  'burst': 1,
                                                                                  'quota_source': 'docs/references/official_models/product-pricing-api-model/productPricingV0.json#getItemOffersBatch '
                                                                                                  'usage '
                                                                                                  'plan',
                                                                                  'authority': 'seller',
                                                                                  'sensitive_response': False,
                                                                                  'response_mode': 'redacted',
                                                                                  'notes': 'Returns the '
                                                                                           'lowest priced '
                                                                                           'offers for a '
                                                                                           'batch of items '
                                                                                           'based on ASIN.'},
 ('seller_api_product_pricing', 'GET /products/pricing/v0/items/{Asin}/offers'): {'read_only': True,
                                                                                  'rate': 0.5,
                                                                                  'burst': 1,
                                                                                  'quota_source': 'docs/references/official_models/product-pricing-api-model/productPricingV0.json#getItemOffers '
                                                                                                  'usage '
                                                                                                  'plan',
                                                                                  'authority': 'seller',
                                                                                  'sensitive_response': False,
                                                                                  'response_mode': 'redacted',
                                                                                  'notes': 'Returns the lowest priced offers for a single item based on ASIN.'},
 ('seller_api_product_pricing', 'POST /batches/products/pricing/v0/listingOffers'): {'read_only': True,
                                                                                     'rate': 0.5,
                                                                                     'burst': 1,
                                                                                     'quota_source': 'docs/references/official_models/product-pricing-api-model/productPricingV0.json#getListingOffersBatch '
                                                                                                     'usage '
                                                                                                     'plan',
                                                                                     'authority': 'seller',
                                                                                     'sensitive_response': False,
                                                                                     'response_mode': 'redacted',
                                                                                     'notes': 'Returns the '
                                                                                              'lowest priced '
                                                                                              'offers for a '
                                                                                              'batch of '
                                                                                              'listings by '
                                                                                              'SKU.'},
 ('seller_api_product_pricing', 'POST /batches/products/pricing/2022-05-01/offer/featuredOfferExpectedPrice'): {'read_only': True,
                                                                                                                'rate': 0.033,
                                                                                                                'burst': 1,
                                                                                                                'quota_source': 'docs/references/official_models/product-pricing-api-model/productPricing_2022-05-01.json#getFeaturedOfferExpectedPriceBatch '
                                                                                                                                'usage '
                                                                                                                                'plan',
                                                                                                                'authority': 'seller',
                                                                                                                'sensitive_response': False,
                                                                                                                'response_mode': 'redacted',
                                                                                                                'notes': 'Returns '
                                                                                                                         'the '
                                                                                                                         'set '
                                                                                                                         'of '
                                                                                                                         'responses '
                                                                                                                         'that '
                                                                                                                         'correspond '
                                                                                                                         'to '
                                                                                                                         'the '
                                                                                                                         'batched '
                                                                                                                         'list '
                                                                                                                         'of '
                                                                                                                         'up '
                                                                                                                         'to '
                                                                                                                         '40 '
                                                                                                                         'requests '
                                                                                                                         'defined '
                                                                                                                         'in '
                                                                                                                         'the '
                                                                                                                         'request '
                                                                                                                         'body. '
                                                                                                                         'The '
                                                                                                                         'response '
                                                                                                                         'for '
                                                                                                                         'each '
                                                                                                                         'successful '
                                                                                                                         '(HTTP '
                                                                                                                         'status '
                                                                                                                         'code '
                                                                                                                         '200) '
                                                                                                                         'request '
                                                                                                                         'in '
                                                                                                                         'the '
                                                                                                                         'set '
                                                                                                                         'includes '
                                                                                                                         'the '
                                                                                                                         'computed '
                                                                                                                         'listing '
                                                                                                                         'price '
                                                                                                                         'at '
                                                                                                                         'or '
                                                                                                                         'below '
                                                                                                                         'which '
                                                                                                                         'a '
                                                                                                                         'seller '
                                                                                                                         'can '
                                                                                                                         'expect '
                                                                                                                         'to '
                                                                                                                         'become '
                                                                                                                         'the '
                                                                                                                         'featured '
                                                                                                                         'offer '
                                                                                                                         '(before '
                                                                                                                         'applicable '
                                                                                                                         'promotions). '
                                                                                                                         'This '
                                                                                                                         'is '
                                                                                                                         'called '
                                                                                                                         'the '
                                                                                                                         'featured '
                                                                                                                         'offer '
                                                                                                                         'expected '
                                                                                                                         'price '
                                                                                                                         '(FOEP). '
                                                                                                                         'Featured '
                                                                                                                         'offer '
                                                                                                                         'is '
                                                                                                                         'not '
                                                                                                                         'guaranteed '
                                                                                                                         'because '
                                                                                                                         'competing '
                                                                                                                         'offers '
                                                                                                                         'might '
                                                                                                                         'change. '
                                                                                                                         'Other '
                                                                                                                         'offers '
                                                                                                                         'might '
                                                                                                                         'be '
                                                                                                                         'featured '
                                                                                                                         'based '
                                                                                                                         'on '
                                                                                                                         'factors '
                                                                                                                         'such '
                                                                                                                         'as '
                                                                                                                         'fulfillment '
                                                                                                                         'capabilities '
                                                                                                                         'to '
                                                                                                                         'a '
                                                                                                                         'specific '
                                                                                                                         'customer. '
                                                                                                                         'The '
                                                                                                                         'response '
                                                                                                                         'to '
                                                                                                                         'an '
                                                                                                                         'unsuccessful '
                                                                                                                         'request '
                                                                                                                         'includes '
                                                                                                                         'the '
                                                                                                                         'available '
                                                                                                                         'error '
                                                                                                                         'text.'},
 ('seller_api_product_pricing', 'POST /batches/products/pricing/2022-05-01/items/competitiveSummary'): {'read_only': True,
                                                                                                        'rate': 0.033,
                                                                                                        'burst': 1,
                                                                                                        'quota_source': 'docs/references/official_models/product-pricing-api-model/productPricing_2022-05-01.json#getCompetitiveSummary '
                                                                                                                        'usage '
                                                                                                                        'plan',
                                                                                                        'authority': 'seller',
                                                                                                        'sensitive_response': False,
                                                                                                        'response_mode': 'redacted',
                                                                                                        'notes': 'Returns '
                                                                                                                 'the '
                                                                                                                 'competitive '
                                                                                                                 'summary '
                                                                                                                 'response, '
                                                                                                                 'including '
                                                                                                                 'featured '
                                                                                                                 'buying '
                                                                                                                 'options '
                                                                                                                 'for '
                                                                                                                 'the '
                                                                                                                 'ASIN '
                                                                                                                 'and '
                                                                                                                 '`marketplaceId` '
                                                                                                                 'combination.'},
 ('seller_api_product_type_definitions', 'GET /definitions/2020-09-01/productTypes'): {'read_only': True,
                                                                                       'rate': 5.0,
                                                                                       'burst': 10,
                                                                                       'quota_source': 'docs/references/official_models/product-type-definitions-api-model/definitionsProductTypes_2020-09-01.json#searchDefinitionsProductTypes '
                                                                                                       'usage '
                                                                                                       'plan',
                                                                                       'authority': 'seller',
                                                                                       'sensitive_response': False,
                                                                                       'response_mode': 'redacted',
                                                                                       'notes': 'Search for '
                                                                                                'and return '
                                                                                                'a list of '
                                                                                                'Amazon '
                                                                                                'product '
                                                                                                'types that '
                                                                                                'have '
                                                                                                'definitions '
                                                                                                'available.'},
 ('seller_api_product_type_definitions', 'GET /definitions/2020-09-01/productTypes/{productType}'): {'read_only': True,
                                                                                                     'rate': 5.0,
                                                                                                     'burst': 10,
                                                                                                     'quota_source': 'docs/references/official_models/product-type-definitions-api-model/definitionsProductTypes_2020-09-01.json#getDefinitionsProductType '
                                                                                                                     'usage '
                                                                                                                     'plan',
                                                                                                     'authority': 'seller',
                                                                                                     'sensitive_response': True,
                                                                                                     'response_mode': 'redacted',
                                                                                                     'notes': 'Schema '
                                                                                                              'and '
                                                                                                              'meta-schema '
                                                                                                              'resource '
                                                                                                              'URLs '
                                                                                                              'are '
                                                                                                              'document '
                                                                                                              'capabilities; '
                                                                                                              'retain '
                                                                                                              'internally '
                                                                                                              'and '
                                                                                                              'only '
                                                                                                              'fetch '
                                                                                                              'through '
                                                                                                              'bounded '
                                                                                                              'allowlisted '
                                                                                                              'document '
                                                                                                              'handling.'},
 ('seller_api_promotions', 'GET /promotions/2025-12-01/promotions'): {'read_only': True,
                                                                      'rate': 0.1,
                                                                      'burst': 4,
                                                                      'quota_source': 'docs/references/official_models/promotions-api-model/promotions_2025-12-01.json#searchPromotions '
                                                                                      'usage plan',
                                                                      'authority': 'seller',
                                                                      'sensitive_response': False,
                                                                      'response_mode': 'redacted',
                                                                      'notes': 'Search and filter promotions '
                                                                               'based on various criteria. '
                                                                               'Returns a paginated list of '
                                                                               'promotion summaries.'},
 ('seller_api_promotions', 'GET /promotions/2025-12-01/promotions/{promotionId}'): {'read_only': True,
                                                                                    'rate': 0.1,
                                                                                    'burst': 2,
                                                                                    'quota_source': 'docs/references/official_models/promotions-api-model/promotions_2025-12-01.json#getPromotion '
                                                                                                    'usage '
                                                                                                    'plan',
                                                                                    'authority': 'seller',
                                                                                    'sensitive_response': False,
                                                                                    'response_mode': 'redacted',
                                                                                    'notes': 'Retrieve '
                                                                                             'details of a '
                                                                                             'specified '
                                                                                             'promotion.'},
 ('seller_api_promotions', 'GET /promotions/2025-12-01/promotions/{promotionId}/selections/{selectionId}'): {'read_only': True,
                                                                                                             'rate': 0.1,
                                                                                                             'burst': 2,
                                                                                                             'quota_source': 'docs/references/official_models/promotions-api-model/promotions_2025-12-01.json#getSelection '
                                                                                                                             'usage '
                                                                                                                             'plan',
                                                                                                             'authority': 'seller',
                                                                                                             'sensitive_response': False,
                                                                                                             'response_mode': 'redacted',
                                                                                                             'notes': 'Only '
                                                                                                                      'ITEMS '
                                                                                                                      'selection '
                                                                                                                      'type '
                                                                                                                      'is '
                                                                                                                      'supported; '
                                                                                                                      'preserve '
                                                                                                                      'revisionId '
                                                                                                                      'and '
                                                                                                                      'pagination '
                                                                                                                      'bounds.'},
 ('seller_api_replenishment', 'POST /replenishment/2022-11-07/sellingPartners/metrics/search'): {'read_only': True,
                                                                                                 'rate': 1.0,
                                                                                                 'burst': 1,
                                                                                                 'quota_source': 'docs/references/official_models/replenishment-api-model/replenishment-2022-11-07.json#getSellingPartnerMetrics '
                                                                                                                 'usage '
                                                                                                                 'plan',
                                                                                                 'authority': 'seller',
                                                                                                 'sensitive_response': False,
                                                                                                 'response_mode': 'redacted',
                                                                                                 'notes': 'Returns '
                                                                                                          'aggregated '
                                                                                                          'replenishment '
                                                                                                          'program '
                                                                                                          'metrics '
                                                                                                          'for '
                                                                                                          'a '
                                                                                                          'selling '
                                                                                                          'partner. '},
 ('seller_api_replenishment', 'POST /replenishment/2022-11-07/offers/metrics/search'): {'read_only': True,
                                                                                        'rate': 1.0,
                                                                                        'burst': 1,
                                                                                        'quota_source': 'docs/references/official_models/replenishment-api-model/replenishment-2022-11-07.json#listOfferMetrics '
                                                                                                        'usage '
                                                                                                        'plan',
                                                                                        'authority': 'seller',
                                                                                        'sensitive_response': False,
                                                                                        'response_mode': 'redacted',
                                                                                        'notes': 'Returns '
                                                                                                 'aggregated '
                                                                                                 'replenishment '
                                                                                                 'program '
                                                                                                 'metrics '
                                                                                                 'for a '
                                                                                                 'selling '
                                                                                                 "partner's "
                                                                                                 'offers.'},
 ('seller_api_replenishment', 'POST /replenishment/2022-11-07/offers/search'): {'read_only': True,
                                                                                'rate': 1.0,
                                                                                'burst': 1,
                                                                                'quota_source': 'docs/references/official_models/replenishment-api-model/replenishment-2022-11-07.json#listOffers '
                                                                                                'usage plan',
                                                                                'authority': 'seller',
                                                                                'sensitive_response': False,
                                                                                'response_mode': 'redacted',
                                                                                'notes': 'Returns the '
                                                                                         'details of a '
                                                                                         "selling partner's "
                                                                                         'replenishment '
                                                                                         'program offers.'},
 ('seller_api_reports', 'GET /reports/2021-06-30/reports'): {'read_only': True,
                                                             'rate': 0.0222,
                                                             'burst': 10,
                                                             'quota_source': 'docs/references/official_models/reports-api-model/reports_2021-06-30.json#getReports '
                                                                             'usage plan',
                                                             'authority': 'seller',
                                                             'sensitive_response': False,
                                                             'response_mode': 'redacted',
                                                             'notes': 'Returns report details for the '
                                                                      'reports that match the filters that '
                                                                      'you specify.'},
 ('seller_api_reports', 'POST /reports/2021-06-30/reports'): {'read_only': False,
                                                              'rate': 0.0167,
                                                              'burst': 15,
                                                              'quota_source': 'docs/references/official_models/reports-api-model/reports_2021-06-30.json#createReport '
                                                                              'usage plan',
                                                              'authority': 'seller',
                                                              'sensitive_response': False,
                                                              'response_mode': 'redacted',
                                                              'readback': {'operation_key': 'GET '
                                                                                            '/reports/2021-06-30/reports/{reportId}',
                                                                           'path_bindings': {'reportId': 'response.reportId'},
                                                                           'query_bindings': {}},
                                                              'notes': 'Accepted reportId is not report '
                                                                       'completion. Reconcile '
                                                                       'processingStatus before claiming '
                                                                       'success.'},
 ('seller_api_reports', 'DELETE /reports/2021-06-30/reports/{reportId}'): {'read_only': False,
                                                                           'rate': 0.0222,
                                                                           'burst': 10,
                                                                           'quota_source': 'docs/references/official_models/reports-api-model/reports_2021-06-30.json#cancelReport '
                                                                                           'usage plan',
                                                                           'authority': 'seller',
                                                                           'sensitive_response': False,
                                                                           'response_mode': 'redacted',
                                                                           'readback': {'operation_key': 'GET '
                                                                                                         '/reports/2021-06-30/reports/{reportId}',
                                                                                        'path_bindings': {'reportId': 'path.reportId'},
                                                                                        'query_bindings': {}},
                                                                           'notes': 'Cancels the report that '
                                                                                    'you specify. Only '
                                                                                    'reports with '
                                                                                    '`processingStatus=IN_QUEUE` '
                                                                                    'can be cancelled. '
                                                                                    'Cancelled reports are '
                                                                                    'returned in subsequent '
                                                                                    'calls to the '
                                                                                    '`getReport` and '
                                                                                    '`getReports` '
                                                                                    'operations.'},
 ('seller_api_reports', 'GET /reports/2021-06-30/reports/{reportId}'): {'read_only': True,
                                                                        'rate': 2.0,
                                                                        'burst': 15,
                                                                        'quota_source': 'docs/references/official_models/reports-api-model/reports_2021-06-30.json#getReport '
                                                                                        'usage plan',
                                                                        'authority': 'seller',
                                                                        'sensitive_response': False,
                                                                        'response_mode': 'redacted',
                                                                        'notes': 'Returns report details '
                                                                                 '(including the '
                                                                                 '`reportDocumentId`, if '
                                                                                 'available) for the report '
                                                                                 'that you specify.'},
 ('seller_api_reports', 'GET /reports/2021-06-30/schedules'): {'read_only': True,
                                                               'rate': 0.0222,
                                                               'burst': 10,
                                                               'quota_source': 'docs/references/official_models/reports-api-model/reports_2021-06-30.json#getReportSchedules '
                                                                               'usage plan',
                                                               'authority': 'seller',
                                                               'sensitive_response': False,
                                                               'response_mode': 'redacted',
                                                               'notes': 'Returns report schedule details '
                                                                        'that match the filters that you '
                                                                        'specify.'},
 ('seller_api_reports', 'POST /reports/2021-06-30/schedules'): {'read_only': False,
                                                                'rate': 0.0222,
                                                                'burst': 10,
                                                                'quota_source': 'docs/references/official_models/reports-api-model/reports_2021-06-30.json#createReportSchedule '
                                                                                'usage plan',
                                                                'authority': 'seller',
                                                                'sensitive_response': False,
                                                                'response_mode': 'redacted',
                                                                'readback': {'operation_key': 'GET '
                                                                                              '/reports/2021-06-30/schedules/{reportScheduleId}',
                                                                             'path_bindings': {'reportScheduleId': 'response.reportScheduleId'},
                                                                             'query_bindings': {}},
                                                                'notes': 'Creates a recurring report '
                                                                         'schedule and replaces an existing '
                                                                         'schedule for the same report type '
                                                                         'and marketplaces.'},
 ('seller_api_reports', 'DELETE /reports/2021-06-30/schedules/{reportScheduleId}'): {'read_only': False,
                                                                                     'rate': 0.0222,
                                                                                     'burst': 10,
                                                                                     'quota_source': 'docs/references/official_models/reports-api-model/reports_2021-06-30.json#cancelReportSchedule '
                                                                                                     'usage '
                                                                                                     'plan',
                                                                                     'authority': 'seller',
                                                                                     'sensitive_response': False,
                                                                                     'response_mode': 'redacted',
                                                                                     'readback': {'operation_key': 'GET '
                                                                                                                   '/reports/2021-06-30/schedules/{reportScheduleId}',
                                                                                                  'path_bindings': {'reportScheduleId': 'path.reportScheduleId'},
                                                                                                  'query_bindings': {}},
                                                                                     'notes': 'Readback '
                                                                                              'absence is '
                                                                                              'expected '
                                                                                              'after '
                                                                                              'cancellation; '
                                                                                              'transport or '
                                                                                              'authorization '
                                                                                              'errors do not '
                                                                                              'prove '
                                                                                              'absence.'},
 ('seller_api_reports', 'GET /reports/2021-06-30/schedules/{reportScheduleId}'): {'read_only': True,
                                                                                  'rate': 0.0222,
                                                                                  'burst': 10,
                                                                                  'quota_source': 'docs/references/official_models/reports-api-model/reports_2021-06-30.json#getReportSchedule '
                                                                                                  'usage '
                                                                                                  'plan',
                                                                                  'authority': 'seller',
                                                                                  'sensitive_response': False,
                                                                                  'response_mode': 'redacted',
                                                                                  'notes': 'Returns report '
                                                                                           'schedule details '
                                                                                           'for the report '
                                                                                           'schedule that '
                                                                                           'you specify.'},
 ('seller_api_reports', 'GET /reports/2021-06-30/documents/{reportDocumentId}'): {'read_only': True,
                                                                                  'rate': 0.0167,
                                                                                  'burst': 15,
                                                                                  'quota_source': 'docs/references/official_models/reports-api-model/reports_2021-06-30.json#getReportDocument '
                                                                                                  'usage '
                                                                                                  'plan',
                                                                                  'authority': 'seller',
                                                                                  'sensitive_response': True,
                                                                                  'response_mode': 'redacted',
                                                                                  'notes': 'Presigned report '
                                                                                           'URL must remain '
                                                                                           'internal. '
                                                                                           'Restricted '
                                                                                           'report types '
                                                                                           'require '
                                                                                           'restricted-data '
                                                                                           'authorization '
                                                                                           'before document '
                                                                                           'retrieval.'},
 ('seller_api_sales', 'GET /sales/v1/orderMetrics'): {'read_only': True,
                                                      'rate': 0.5,
                                                      'burst': 15,
                                                      'quota_source': 'docs/references/official_models/sales-api-model/sales.json#getOrderMetrics '
                                                                      'usage plan',
                                                      'authority': 'seller',
                                                      'sensitive_response': False,
                                                      'response_mode': 'redacted',
                                                      'notes': 'Returns aggregated order metrics for given '
                                                               'interval, broken down by granularity, for '
                                                               'given buyer type.'},
 ('seller_api_sellers', 'GET /sellers/v1/account'): {'read_only': True,
                                                     'rate': 0.016,
                                                     'burst': 15,
                                                     'quota_source': 'docs/references/official_models/sellers-api-model/sellers.json#getAccount '
                                                                     'usage plan',
                                                     'authority': 'seller',
                                                     'sensitive_response': True,
                                                     'response_mode': 'redacted',
                                                     'notes': 'Returns information about a seller account '
                                                              'and its marketplaces.'},
 ('seller_api_sellers', 'GET /sellers/v1/marketplaceParticipations'): {'read_only': True,
                                                                       'rate': 0.016,
                                                                       'burst': 15,
                                                                       'quota_source': 'docs/references/official_models/sellers-api-model/sellers.json#getMarketplaceParticipations '
                                                                                       'usage plan',
                                                                       'authority': 'seller',
                                                                       'sensitive_response': True,
                                                                       'response_mode': 'redacted',
                                                                       'notes': 'Returns a list of marketplaces where the seller can list items '
                                                                                'and information about the seller\'s participation in those '
                                                                                'marketplaces.'},
 ('seller_api_vehicles', 'GET /catalog/2024-11-01/automotive/vehicles'): {'read_only': True,
                                                                          'rate': 0.1,
                                                                          'burst': 1,
                                                                          'quota_source': 'docs/references/official_models/vehicles-api-model/vehicles_2024-11-01.json#getVehicles '
                                                                                          '(no pinned usage '
                                                                                          'plan; '
                                                                                          'conservative '
                                                                                          'local limit)',
                                                                          'authority': 'seller',
                                                                          'sensitive_response': False,
                                                                          'response_mode': 'redacted',
                                                                          'notes': 'Get the latest '
                                                                                   'collection of vehicles'}}
