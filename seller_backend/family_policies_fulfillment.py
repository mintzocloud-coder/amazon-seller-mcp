"""Explicit fulfillment-family policies pinned to the checked-in official models.

PII and downloadable label/invoice URLs or base64 documents are sensitive; the
redacted response boundary must never expose those payloads. Shipping v2 business
ID, idempotency key, locale; outbound fulfillment service ID; and tracking language
headers are optional in the pinned schemas (no required extra headers).

POST rates, previews, eligibility, time-slot lookup, label retrieval and the three
Shipping v2 PUT lookup endpoints are reads. Generating inbound planning options,
external invoices/labels and collection forms persists provider state and is a write.
Inventory batches mix fetch/update and carry arbitrary nested URI strings, requiring
a separate allowlist. A readback only identifies independent evidence: presence
alone must never be interpreted as proof of cancellation or desired state. Inbound
async operation receipts and writes without exact selected readbacks stay pending.
"""

POLICIES = {('seller_api_amazon_warehousing_and_distribution', 'POST /awd/2024-05-09/inboundOrders'): {'read_only': False,
                                                                                            'rate': 1.0,
                                                                                            'burst': 1,
                                                                                            'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#createInbound '
                                                                                                            'usage '
                                                                                                            'plan',
                                                                                            'authority': 'seller',
                                                                                            'sensitive_response': True,
                                                                                            'response_mode': 'redacted',
                                                                                            'readback': {'operation_key': 'GET '
                                                                                                                          '/awd/2024-05-09/inboundOrders/{orderId}',
                                                                                                         'path_bindings': {'orderId': 'response.orderId'},
                                                                                                         'query_bindings': {}}},
 ('seller_api_amazon_warehousing_and_distribution', 'GET /awd/2024-05-09/inboundOrders/{orderId}'): {'read_only': True,
                                                                                                     'rate': 2.0,
                                                                                                     'burst': 2,
                                                                                                     'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#getInbound '
                                                                                                                     'usage '
                                                                                                                     'plan',
                                                                                                     'authority': 'seller',
                                                                                                     'sensitive_response': True,
                                                                                                     'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'PUT /awd/2024-05-09/inboundOrders/{orderId}'): {'read_only': False,
                                                                                                     'rate': 1.0,
                                                                                                     'burst': 1,
                                                                                                     'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#updateInbound '
                                                                                                                     'usage '
                                                                                                                     'plan',
                                                                                                     'authority': 'seller',
                                                                                                     'sensitive_response': True,
                                                                                                     'response_mode': 'redacted',
                                                                                                     'readback': {'operation_key': 'GET '
                                                                                                                                   '/awd/2024-05-09/inboundOrders/{orderId}',
                                                                                                                  'path_bindings': {'orderId': 'path.orderId'},
                                                                                                                  'query_bindings': {}}},
 ('seller_api_amazon_warehousing_and_distribution', 'POST /awd/2024-05-09/inboundOrders/{orderId}/cancellation'): {'read_only': False,
                                                                                                                   'rate': 1.0,
                                                                                                                   'burst': 1,
                                                                                                                   'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#cancelInbound '
                                                                                                                                   'usage '
                                                                                                                                   'plan',
                                                                                                                   'authority': 'seller',
                                                                                                                   'sensitive_response': True,
                                                                                                                   'response_mode': 'redacted',
                                                                                                                   'readback': {'operation_key': 'GET '
                                                                                                                                                 '/awd/2024-05-09/inboundOrders/{orderId}',
                                                                                                                                'path_bindings': {'orderId': 'path.orderId'},
                                                                                                                                'query_bindings': {}}},
 ('seller_api_amazon_warehousing_and_distribution', 'POST /awd/2024-05-09/inboundOrders/{orderId}/confirmation'): {'read_only': False,
                                                                                                                   'rate': 1.0,
                                                                                                                   'burst': 1,
                                                                                                                   'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#confirmInbound '
                                                                                                                                   'usage '
                                                                                                                                   'plan',
                                                                                                                   'authority': 'seller',
                                                                                                                   'sensitive_response': True,
                                                                                                                   'response_mode': 'redacted',
                                                                                                                   'readback': {'operation_key': 'GET '
                                                                                                                                                 '/awd/2024-05-09/inboundOrders/{orderId}',
                                                                                                                                'path_bindings': {'orderId': 'path.orderId'},
                                                                                                                                'query_bindings': {}}},
 ('seller_api_amazon_warehousing_and_distribution', 'GET /awd/2024-05-09/inboundShipments/{shipmentId}'): {'read_only': True,
                                                                                                           'rate': 2.0,
                                                                                                           'burst': 2,
                                                                                                           'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#getInboundShipment '
                                                                                                                           'usage '
                                                                                                                           'plan',
                                                                                                           'authority': 'seller',
                                                                                                           'sensitive_response': True,
                                                                                                           'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'GET /awd/2024-05-09/inboundShipments/{shipmentId}/labels'): {'read_only': True,
                                                                                                                  'rate': 1.0,
                                                                                                                  'burst': 2,
                                                                                                                  'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#getInboundShipmentLabels '
                                                                                                                                  'usage '
                                                                                                                                  'plan',
                                                                                                                  'authority': 'seller',
                                                                                                                  'sensitive_response': True,
                                                                                                                  'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'GET /awd/2024-05-09/inboundShipments/{shipmentId}/labelPageTypes'): {'read_only': True,
                                                                                                                          'rate': 1.0,
                                                                                                                          'burst': 2,
                                                                                                                          'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#getLabelPageTypes '
                                                                                                                                          'usage '
                                                                                                                                          'plan',
                                                                                                                          'authority': 'seller',
                                                                                                                          'sensitive_response': True,
                                                                                                                          'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'PUT /awd/2024-05-09/inboundShipments/{shipmentId}/transport'): {'read_only': False,
                                                                                                                     'rate': 1.0,
                                                                                                                     'burst': 1,
                                                                                                                     'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#updateInboundShipmentTransportDetails '
                                                                                                                                     'usage '
                                                                                                                                     'plan',
                                                                                                                     'authority': 'seller',
                                                                                                                     'sensitive_response': True,
                                                                                                                     'response_mode': 'redacted',
                                                                                                                     'readback': {'operation_key': 'GET '
                                                                                                                                                   '/awd/2024-05-09/inboundShipments/{shipmentId}',
                                                                                                                                  'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                                                                  'query_bindings': {}}},
 ('seller_api_amazon_warehousing_and_distribution', 'POST /awd/2024-05-09/inboundEligibility'): {'read_only': True,
                                                                                                 'rate': 1.0,
                                                                                                 'burst': 1,
                                                                                                 'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#checkInboundEligibility '
                                                                                                                 'usage '
                                                                                                                 'plan',
                                                                                                 'authority': 'seller',
                                                                                                 'sensitive_response': True,
                                                                                                 'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'GET /awd/2024-05-09/inboundShipments'): {'read_only': True,
                                                                                              'rate': 1.0,
                                                                                              'burst': 1,
                                                                                              'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#listInboundShipments '
                                                                                                              'usage '
                                                                                                              'plan',
                                                                                              'authority': 'seller',
                                                                                              'sensitive_response': True,
                                                                                              'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'GET /awd/2024-05-09/inventory'): {'read_only': True,
                                                                                       'rate': 2.0,
                                                                                       'burst': 2,
                                                                                       'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#listInventory '
                                                                                                       'usage plan',
                                                                                       'authority': 'seller',
                                                                                       'sensitive_response': True,
                                                                                       'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'GET /awd/2024-05-09/outboundOrders'): {'read_only': True,
                                                                                            'rate': 1.0,
                                                                                            'burst': 1,
                                                                                            'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#listOutbounds '
                                                                                                            'usage '
                                                                                                            'plan',
                                                                                            'authority': 'seller',
                                                                                            'sensitive_response': True,
                                                                                            'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'POST /awd/2024-05-09/outboundOrders'): {'read_only': False,
                                                                                             'rate': 1.0,
                                                                                             'burst': 1,
                                                                                             'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#createOutbound '
                                                                                                             'usage '
                                                                                                             'plan',
                                                                                             'authority': 'seller',
                                                                                             'sensitive_response': True,
                                                                                             'response_mode': 'redacted',
                                                                                             'readback': {'operation_key': 'GET '
                                                                                                                           '/awd/2024-05-09/outboundOrders/{orderId}',
                                                                                                          'path_bindings': {'orderId': 'response.orderId'},
                                                                                                          'query_bindings': {}}},
 ('seller_api_amazon_warehousing_and_distribution', 'GET /awd/2024-05-09/outboundOrders/{orderId}'): {'read_only': True,
                                                                                                      'rate': 1.0,
                                                                                                      'burst': 1,
                                                                                                      'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#getOutbound '
                                                                                                                      'usage '
                                                                                                                      'plan',
                                                                                                      'authority': 'seller',
                                                                                                      'sensitive_response': True,
                                                                                                      'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'PUT /awd/2024-05-09/outboundOrders/{orderId}'): {'read_only': False,
                                                                                                      'rate': 1.0,
                                                                                                      'burst': 1,
                                                                                                      'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#updateOutbound '
                                                                                                                      'usage '
                                                                                                                      'plan',
                                                                                                      'authority': 'seller',
                                                                                                      'sensitive_response': True,
                                                                                                      'response_mode': 'redacted',
                                                                                                      'readback': {'operation_key': 'GET '
                                                                                                                                    '/awd/2024-05-09/outboundOrders/{orderId}',
                                                                                                                   'path_bindings': {'orderId': 'path.orderId'},
                                                                                                                   'query_bindings': {}}},
 ('seller_api_amazon_warehousing_and_distribution', 'POST /awd/2024-05-09/outboundOrders/{orderId}/confirmation'): {'read_only': False,
                                                                                                                    'rate': 1.0,
                                                                                                                    'burst': 1,
                                                                                                                    'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#confirmOutbound '
                                                                                                                                    'usage '
                                                                                                                                    'plan',
                                                                                                                    'authority': 'seller',
                                                                                                                    'sensitive_response': True,
                                                                                                                    'response_mode': 'redacted',
                                                                                                                    'readback': {'operation_key': 'GET '
                                                                                                                                                  '/awd/2024-05-09/outboundOrders/{orderId}',
                                                                                                                                 'path_bindings': {'orderId': 'path.orderId'},
                                                                                                                                 'query_bindings': {}}},
 ('seller_api_amazon_warehousing_and_distribution', 'GET /awd/2024-05-09/replenishmentOrders'): {'read_only': True,
                                                                                                 'rate': 0.1,
                                                                                                 'burst': 1,
                                                                                                 'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#listReplenishmentOrders '
                                                                                                                 '(conservative '
                                                                                                                 'fallback: '
                                                                                                                 'no '
                                                                                                                 'documented '
                                                                                                                 'rate/burst)',
                                                                                                 'authority': 'seller',
                                                                                                 'sensitive_response': True,
                                                                                                 'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'POST /awd/2024-05-09/replenishmentOrders'): {'read_only': False,
                                                                                                  'rate': 0.1,
                                                                                                  'burst': 1,
                                                                                                  'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#createReplenishmentOrder '
                                                                                                                  '(conservative '
                                                                                                                  'fallback: '
                                                                                                                  'no '
                                                                                                                  'documented '
                                                                                                                  'rate/burst)',
                                                                                                  'authority': 'seller',
                                                                                                  'sensitive_response': True,
                                                                                                  'response_mode': 'redacted',
                                                                                                  'readback': {'operation_key': 'GET '
                                                                                                                                '/awd/2024-05-09/replenishmentOrders/{orderId}',
                                                                                                               'path_bindings': {'orderId': 'response.orderId'},
                                                                                                               'query_bindings': {}}},
 ('seller_api_amazon_warehousing_and_distribution', 'GET /awd/2024-05-09/replenishmentOrders/{orderId}'): {'read_only': True,
                                                                                                           'rate': 0.1,
                                                                                                           'burst': 1,
                                                                                                           'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#getReplenishmentOrder '
                                                                                                                           '(conservative '
                                                                                                                           'fallback: '
                                                                                                                           'no '
                                                                                                                           'documented '
                                                                                                                           'rate/burst)',
                                                                                                           'authority': 'seller',
                                                                                                           'sensitive_response': True,
                                                                                                           'response_mode': 'redacted'},
 ('seller_api_amazon_warehousing_and_distribution', 'POST /awd/2024-05-09/replenishmentOrders/{orderId}/confirmation'): {'read_only': False,
                                                                                                                         'rate': 0.1,
                                                                                                                         'burst': 1,
                                                                                                                         'quota_source': 'docs/references/official_models/amazon-warehousing-and-distribution-model/awd_2024-05-09.json#confirmReplenishmentOrder '
                                                                                                                                         '(conservative '
                                                                                                                                         'fallback: '
                                                                                                                                         'no '
                                                                                                                                         'documented '
                                                                                                                                         'rate/burst)',
                                                                                                                         'authority': 'seller',
                                                                                                                         'sensitive_response': True,
                                                                                                                         'response_mode': 'redacted',
                                                                                                                         'readback': {'operation_key': 'GET '
                                                                                                                                                       '/awd/2024-05-09/replenishmentOrders/{orderId}',
                                                                                                                                      'path_bindings': {'orderId': 'path.orderId'},
                                                                                                                                      'query_bindings': {}}},
 ('seller_api_delivery_by_amazon', 'POST /delivery/2022-07-01/invoice'): {'read_only': False,
                                                                          'rate': 1.133,
                                                                          'burst': 25,
                                                                          'quota_source': 'docs/references/official_models/delivery-by-amazon/deliveryShipmentInvoiceV2022-07-01.json#submitInvoice '
                                                                                          'usage plan',
                                                                          'authority': 'seller',
                                                                          'sensitive_response': True,
                                                                          'response_mode': 'redacted'},
 ('seller_api_delivery_by_amazon', 'GET /delivery/2022-07-01/invoice/status'): {'read_only': True,
                                                                                'rate': 1.133,
                                                                                'burst': 25,
                                                                                'quota_source': 'docs/references/official_models/delivery-by-amazon/deliveryShipmentInvoiceV2022-07-01.json#getInvoiceStatus '
                                                                                                'usage plan',
                                                                                'authority': 'seller',
                                                                                'sensitive_response': True,
                                                                                'response_mode': 'redacted'},
 ('seller_api_easy_ship', 'POST /easyShip/2022-03-23/timeSlot'): {'read_only': True,
                                                                  'rate': 1.0,
                                                                  'burst': 5,
                                                                  'quota_source': 'docs/references/official_models/easy-ship-model/easyShip_2022-03-23.json#listHandoverSlots '
                                                                                  'usage plan',
                                                                  'authority': 'seller',
                                                                  'sensitive_response': True,
                                                                  'response_mode': 'redacted'},
 ('seller_api_easy_ship', 'GET /easyShip/2022-03-23/package'): {'read_only': True,
                                                                'rate': 1.0,
                                                                'burst': 5,
                                                                'quota_source': 'docs/references/official_models/easy-ship-model/easyShip_2022-03-23.json#getScheduledPackage '
                                                                                'usage plan',
                                                                'authority': 'seller',
                                                                'sensitive_response': True,
                                                                'response_mode': 'redacted'},
 ('seller_api_easy_ship', 'POST /easyShip/2022-03-23/package'): {'read_only': False,
                                                                 'rate': 1.0,
                                                                 'burst': 5,
                                                                 'quota_source': 'docs/references/official_models/easy-ship-model/easyShip_2022-03-23.json#createScheduledPackage '
                                                                                 'usage plan',
                                                                 'authority': 'seller',
                                                                 'sensitive_response': True,
                                                                 'response_mode': 'redacted',
                                                                 'readback': {'operation_key': 'GET '
                                                                                               '/easyShip/2022-03-23/package',
                                                                              'path_bindings': {},
                                                                              'query_bindings': {'amazonOrderId': 'body.amazonOrderId',
                                                                                                 'marketplaceId': 'body.marketplaceId'}}},
 ('seller_api_easy_ship', 'PATCH /easyShip/2022-03-23/package'): {'read_only': False,
                                                                  'rate': 1.0,
                                                                  'burst': 5,
                                                                  'quota_source': 'docs/references/official_models/easy-ship-model/easyShip_2022-03-23.json#updateScheduledPackages '
                                                                                  'usage plan',
                                                                  'authority': 'seller',
                                                                  'sensitive_response': True,
                                                                  'response_mode': 'redacted'},
 ('seller_api_easy_ship', 'POST /easyShip/2022-03-23/packages/bulk'): {'read_only': False,
                                                                       'rate': 1.0,
                                                                       'burst': 5,
                                                                       'quota_source': 'docs/references/official_models/easy-ship-model/easyShip_2022-03-23.json#createScheduledPackageBulk '
                                                                                       'usage plan',
                                                                       'authority': 'seller',
                                                                       'sensitive_response': True,
                                                                       'response_mode': 'redacted'},
 ('seller_api_external_fulfillment', 'POST /externalFulfillment/inventory/2024-09-11/inventories'): {'read_only': False,
                                                                                                     'rate': 0.1,
                                                                                                     'burst': 1,
                                                                                                     'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentInventory_2024-09-11.json#batchInventory '
                                                                                                                     '(conservative '
                                                                                                                     'fallback: '
                                                                                                                     'no '
                                                                                                                     'documented '
                                                                                                                     'rate/burst)',
                                                                                                     'authority': 'seller',
                                                                                                     'sensitive_response': True,
                                                                                                     'response_mode': 'redacted',
                                                                                                     'conditional_classifier': 'bounded_inventory_batch',
                                                                                                     'notes': 'Exact '
                                                                                                              'nested '
                                                                                                              'fetch/update '
                                                                                                              'URI '
                                                                                                              'allowlist, '
                                                                                                              'marketplace '
                                                                                                              'scope, '
                                                                                                              'duplicate '
                                                                                                              'exclusion, '
                                                                                                              'provider '
                                                                                                              'resource '
                                                                                                              'and '
                                                                                                              'sequence '
                                                                                                              'readback '
                                                                                                              'required. '
                                                                                                              'All-fetch '
                                                                                                              'batches '
                                                                                                              'are '
                                                                                                              'read-only; '
                                                                                                              'updates '
                                                                                                              'use '
                                                                                                              'durable '
                                                                                                              'jobs.'},
 ('seller_api_external_fulfillment', 'GET /externalFulfillment/2024-09-11/returns'): {'read_only': True,
                                                                                      'rate': 0.1,
                                                                                      'burst': 1,
                                                                                      'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentReturns_2024-09-11.json#listReturns '
                                                                                                      '(conservative '
                                                                                                      'fallback: no '
                                                                                                      'documented '
                                                                                                      'rate/burst)',
                                                                                      'authority': 'seller',
                                                                                      'sensitive_response': True,
                                                                                      'response_mode': 'redacted'},
 ('seller_api_external_fulfillment', 'GET /externalFulfillment/2024-09-11/returns/{returnId}'): {'read_only': True,
                                                                                                 'rate': 0.1,
                                                                                                 'burst': 1,
                                                                                                 'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentReturns_2024-09-11.json#getReturn '
                                                                                                                 '(conservative '
                                                                                                                 'fallback: '
                                                                                                                 'no '
                                                                                                                 'documented '
                                                                                                                 'rate/burst)',
                                                                                                 'authority': 'seller',
                                                                                                 'sensitive_response': True,
                                                                                                 'response_mode': 'redacted'},
 ('seller_api_external_fulfillment', 'GET /externalFulfillment/2024-09-11/shipments'): {'read_only': True,
                                                                                        'rate': 0.1,
                                                                                        'burst': 1,
                                                                                        'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentShipments_2024-09-11.json#getShipments '
                                                                                                        '(conservative '
                                                                                                        'fallback: no '
                                                                                                        'documented '
                                                                                                        'rate/burst)',
                                                                                        'authority': 'seller',
                                                                                        'sensitive_response': True,
                                                                                        'response_mode': 'redacted'},
 ('seller_api_external_fulfillment', 'GET /externalFulfillment/2024-09-11/shipments/{shipmentId}'): {'read_only': True,
                                                                                                     'rate': 0.1,
                                                                                                     'burst': 1,
                                                                                                     'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentShipments_2024-09-11.json#getShipment '
                                                                                                                     '(conservative '
                                                                                                                     'fallback: '
                                                                                                                     'no '
                                                                                                                     'documented '
                                                                                                                     'rate/burst)',
                                                                                                     'authority': 'seller',
                                                                                                     'sensitive_response': True,
                                                                                                     'response_mode': 'redacted'},
 ('seller_api_external_fulfillment', 'POST /externalFulfillment/2024-09-11/shipments/{shipmentId}'): {'read_only': False,
                                                                                                      'rate': 0.1,
                                                                                                      'burst': 1,
                                                                                                      'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentShipments_2024-09-11.json#processShipment '
                                                                                                                      '(conservative '
                                                                                                                      'fallback: '
                                                                                                                      'no '
                                                                                                                      'documented '
                                                                                                                      'rate/burst)',
                                                                                                      'authority': 'seller',
                                                                                                      'sensitive_response': True,
                                                                                                      'response_mode': 'redacted',
                                                                                                      'readback': {'operation_key': 'GET '
                                                                                                                                    '/externalFulfillment/2024-09-11/shipments/{shipmentId}',
                                                                                                                   'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                                                   'query_bindings': {}}},
 ('seller_api_external_fulfillment', 'POST /externalFulfillment/2024-09-11/shipments/{shipmentId}/packages'): {'read_only': False,
                                                                                                               'rate': 0.1,
                                                                                                               'burst': 1,
                                                                                                               'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentShipments_2024-09-11.json#createPackages '
                                                                                                                               '(conservative '
                                                                                                                               'fallback: '
                                                                                                                               'no '
                                                                                                                               'documented '
                                                                                                                               'rate/burst)',
                                                                                                               'authority': 'seller',
                                                                                                               'sensitive_response': True,
                                                                                                               'response_mode': 'redacted',
                                                                                                               'readback': {'operation_key': 'GET '
                                                                                                                                             '/externalFulfillment/2024-09-11/shipments/{shipmentId}',
                                                                                                                            'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                                                            'query_bindings': {}}},
 ('seller_api_external_fulfillment', 'PUT /externalFulfillment/2024-09-11/shipments/{shipmentId}/packages/{packageId}'): {'read_only': False,
                                                                                                                          'rate': 0.1,
                                                                                                                          'burst': 1,
                                                                                                                          'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentShipments_2024-09-11.json#updatePackage '
                                                                                                                                          '(conservative '
                                                                                                                                          'fallback: '
                                                                                                                                          'no '
                                                                                                                                          'documented '
                                                                                                                                          'rate/burst)',
                                                                                                                          'authority': 'seller',
                                                                                                                          'sensitive_response': True,
                                                                                                                          'response_mode': 'redacted',
                                                                                                                          'readback': {'operation_key': 'GET '
                                                                                                                                                        '/externalFulfillment/2024-09-11/shipments/{shipmentId}',
                                                                                                                                       'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                                                                       'query_bindings': {}}},
 ('seller_api_external_fulfillment', 'PATCH /externalFulfillment/2024-09-11/shipments/{shipmentId}/packages/{packageId}'): {'read_only': False,
                                                                                                                            'rate': 0.1,
                                                                                                                            'burst': 1,
                                                                                                                            'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentShipments_2024-09-11.json#updatePackageStatus '
                                                                                                                                            '(conservative '
                                                                                                                                            'fallback: '
                                                                                                                                            'no '
                                                                                                                                            'documented '
                                                                                                                                            'rate/burst)',
                                                                                                                            'authority': 'seller',
                                                                                                                            'sensitive_response': True,
                                                                                                                            'response_mode': 'redacted',
                                                                                                                            'readback': {'operation_key': 'GET '
                                                                                                                                                          '/externalFulfillment/2024-09-11/shipments/{shipmentId}',
                                                                                                                                         'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                                                                         'query_bindings': {}}},
 ('seller_api_external_fulfillment', 'GET /externalFulfillment/2024-09-11/shipments/{shipmentId}/shippingOptions'): {'read_only': True,
                                                                                                                     'rate': 0.1,
                                                                                                                     'burst': 1,
                                                                                                                     'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentShipments_2024-09-11.json#retrieveShippingOptions '
                                                                                                                                     '(conservative '
                                                                                                                                     'fallback: '
                                                                                                                                     'no '
                                                                                                                                     'documented '
                                                                                                                                     'rate/burst)',
                                                                                                                     'authority': 'seller',
                                                                                                                     'sensitive_response': True,
                                                                                                                     'response_mode': 'redacted'},
 ('seller_api_external_fulfillment', 'POST /externalFulfillment/2024-09-11/shipments/{shipmentId}/invoice'): {'read_only': False,
                                                                                                              'rate': 0.1,
                                                                                                              'burst': 1,
                                                                                                              'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentShipments_2024-09-11.json#generateInvoice '
                                                                                                                              '(conservative '
                                                                                                                              'fallback: '
                                                                                                                              'no '
                                                                                                                              'documented '
                                                                                                                              'rate/burst)',
                                                                                                              'authority': 'seller',
                                                                                                              'sensitive_response': True,
                                                                                                              'response_mode': 'redacted',
                                                                                                              'readback': {'operation_key': 'GET '
                                                                                                                                            '/externalFulfillment/2024-09-11/shipments/{shipmentId}/invoice',
                                                                                                                           'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                                                           'query_bindings': {}}},
 ('seller_api_external_fulfillment', 'GET /externalFulfillment/2024-09-11/shipments/{shipmentId}/invoice'): {'read_only': True,
                                                                                                             'rate': 0.1,
                                                                                                             'burst': 1,
                                                                                                             'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentShipments_2024-09-11.json#retrieveInvoice '
                                                                                                                             '(conservative '
                                                                                                                             'fallback: '
                                                                                                                             'no '
                                                                                                                             'documented '
                                                                                                                             'rate/burst)',
                                                                                                             'authority': 'seller',
                                                                                                             'sensitive_response': True,
                                                                                                             'response_mode': 'redacted'},
 ('seller_api_external_fulfillment', 'PUT /externalFulfillment/2024-09-11/shipments/{shipmentId}/shipLabels'): {'read_only': False,
                                                                                                                'rate': 0.1,
                                                                                                                'burst': 1,
                                                                                                                'quota_source': 'docs/references/official_models/external-fulfillment/externalFulfillmentShipments_2024-09-11.json#generateShipLabels '
                                                                                                                                '(conservative '
                                                                                                                                'fallback: '
                                                                                                                                'no '
                                                                                                                                'documented '
                                                                                                                                'rate/burst)',
                                                                                                                'authority': 'seller',
                                                                                                                'sensitive_response': True,
                                                                                                                'response_mode': 'redacted',
                                                                                                                'readback': {'operation_key': 'GET '
                                                                                                                                              '/externalFulfillment/2024-09-11/shipments/{shipmentId}',
                                                                                                                             'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                                                             'query_bindings': {}}},
 ('seller_api_fba_inbound_eligibility', 'GET /fba/inbound/v1/eligibility/itemPreview'): {'read_only': True,
                                                                                         'rate': 1.0,
                                                                                         'burst': 1,
                                                                                         'quota_source': 'docs/references/official_models/fba-inbound-eligibility-api-model/fbaInbound.json#getItemEligibilityPreview '
                                                                                                         'usage plan',
                                                                                         'authority': 'seller',
                                                                                         'sensitive_response': True,
                                                                                         'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans'): {'read_only': False,
                                                                                   'rate': 2.0,
                                                                                   'burst': 2,
                                                                                   'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#createInboundPlan '
                                                                                                   'usage plan',
                                                                                   'authority': 'seller',
                                                                                   'sensitive_response': True,
                                                                                   'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/boxes'): {'read_only': True,
                                                                                                        'rate': 2.0,
                                                                                                        'burst': 6,
                                                                                                        'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listInboundPlanBoxes '
                                                                                                                        'usage '
                                                                                                                        'plan',
                                                                                                        'authority': 'seller',
                                                                                                        'sensitive_response': True,
                                                                                                        'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/cancellation'): {'read_only': False,
                                                                                                               'rate': 2.0,
                                                                                                               'burst': 2,
                                                                                                               'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#cancelInboundPlan '
                                                                                                                               'usage '
                                                                                                                               'plan',
                                                                                                               'authority': 'seller',
                                                                                                               'sensitive_response': True,
                                                                                                               'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/name'): {'read_only': False,
                                                                                                       'rate': 2.0,
                                                                                                       'burst': 30,
                                                                                                       'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#updateInboundPlanName '
                                                                                                                       'usage '
                                                                                                                       'plan',
                                                                                                       'authority': 'seller',
                                                                                                       'sensitive_response': True,
                                                                                                       'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingGroups/{packingGroupId}/boxes'): {'read_only': True,
                                                                                                                                       'rate': 2.0,
                                                                                                                                       'burst': 30,
                                                                                                                                       'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listPackingGroupBoxes '
                                                                                                                                                       'usage '
                                                                                                                                                       'plan',
                                                                                                                                       'authority': 'seller',
                                                                                                                                       'sensitive_response': True,
                                                                                                                                       'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingGroups/{packingGroupId}/items'): {'read_only': True,
                                                                                                                                       'rate': 2.0,
                                                                                                                                       'burst': 30,
                                                                                                                                       'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listPackingGroupItems '
                                                                                                                                                       'usage '
                                                                                                                                                       'plan',
                                                                                                                                       'authority': 'seller',
                                                                                                                                       'sensitive_response': True,
                                                                                                                                       'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingInformation'): {'read_only': False,
                                                                                                                      'rate': 2.0,
                                                                                                                      'burst': 2,
                                                                                                                      'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#setPackingInformation '
                                                                                                                                      'usage '
                                                                                                                                      'plan',
                                                                                                                      'authority': 'seller',
                                                                                                                      'sensitive_response': True,
                                                                                                                      'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingOptions'): {'read_only': True,
                                                                                                                 'rate': 2.0,
                                                                                                                 'burst': 6,
                                                                                                                 'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listPackingOptions '
                                                                                                                                 'usage '
                                                                                                                                 'plan',
                                                                                                                 'authority': 'seller',
                                                                                                                 'sensitive_response': True,
                                                                                                                 'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingOptions'): {'read_only': False,
                                                                                                                  'rate': 2.0,
                                                                                                                  'burst': 2,
                                                                                                                  'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#generatePackingOptions '
                                                                                                                                  'usage '
                                                                                                                                  'plan',
                                                                                                                  'authority': 'seller',
                                                                                                                  'sensitive_response': True,
                                                                                                                  'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingOptions/{packingOptionId}/confirmation'): {'read_only': False,
                                                                                                                                                 'rate': 2.0,
                                                                                                                                                 'burst': 2,
                                                                                                                                                 'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#confirmPackingOption '
                                                                                                                                                                 'usage '
                                                                                                                                                                 'plan',
                                                                                                                                                 'authority': 'seller',
                                                                                                                                                 'sensitive_response': True,
                                                                                                                                                 'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/pallets'): {'read_only': True,
                                                                                                          'rate': 2.0,
                                                                                                          'burst': 6,
                                                                                                          'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listInboundPlanPallets '
                                                                                                                          'usage '
                                                                                                                          'plan',
                                                                                                          'authority': 'seller',
                                                                                                          'sensitive_response': True,
                                                                                                          'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/placementOptions'): {'read_only': True,
                                                                                                                   'rate': 2.0,
                                                                                                                   'burst': 6,
                                                                                                                   'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listPlacementOptions '
                                                                                                                                   'usage '
                                                                                                                                   'plan',
                                                                                                                   'authority': 'seller',
                                                                                                                   'sensitive_response': True,
                                                                                                                   'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/placementOptions'): {'read_only': False,
                                                                                                                    'rate': 2.0,
                                                                                                                    'burst': 2,
                                                                                                                    'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#generatePlacementOptions '
                                                                                                                                    'usage '
                                                                                                                                    'plan',
                                                                                                                    'authority': 'seller',
                                                                                                                    'sensitive_response': True,
                                                                                                                    'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/placementOptions/{placementOptionId}/confirmation'): {'read_only': False,
                                                                                                                                                     'rate': 2.0,
                                                                                                                                                     'burst': 2,
                                                                                                                                                     'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#confirmPlacementOption '
                                                                                                                                                                     'usage '
                                                                                                                                                                     'plan',
                                                                                                                                                     'authority': 'seller',
                                                                                                                                                     'sensitive_response': True,
                                                                                                                                                     'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/boxes'): {'read_only': True,
                                                                                                                               'rate': 2.0,
                                                                                                                               'burst': 30,
                                                                                                                               'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listShipmentBoxes '
                                                                                                                                               'usage '
                                                                                                                                               'plan',
                                                                                                                               'authority': 'seller',
                                                                                                                               'sensitive_response': True,
                                                                                                                               'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews'): {'read_only': True,
                                                                                                                                               'rate': 2.0,
                                                                                                                                               'burst': 30,
                                                                                                                                               'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listShipmentContentUpdatePreviews '
                                                                                                                                                               'usage '
                                                                                                                                                               'plan',
                                                                                                                                               'authority': 'seller',
                                                                                                                                               'sensitive_response': True,
                                                                                                                                               'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews'): {'read_only': False,
                                                                                                                                                'rate': 2.0,
                                                                                                                                                'burst': 30,
                                                                                                                                                'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#generateShipmentContentUpdatePreviews '
                                                                                                                                                                'usage '
                                                                                                                                                                'plan',
                                                                                                                                                'authority': 'seller',
                                                                                                                                                'sensitive_response': True,
                                                                                                                                                'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews/{contentUpdatePreviewId}'): {'read_only': True,
                                                                                                                                                                        'rate': 2.0,
                                                                                                                                                                        'burst': 30,
                                                                                                                                                                        'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#getShipmentContentUpdatePreview '
                                                                                                                                                                                        'usage '
                                                                                                                                                                                        'plan',
                                                                                                                                                                        'authority': 'seller',
                                                                                                                                                                        'sensitive_response': True,
                                                                                                                                                                        'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews/{contentUpdatePreviewId}/confirmation'): {'read_only': False,
                                                                                                                                                                                      'rate': 2.0,
                                                                                                                                                                                      'burst': 30,
                                                                                                                                                                                      'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#confirmShipmentContentUpdatePreview '
                                                                                                                                                                                                      'usage '
                                                                                                                                                                                                      'plan',
                                                                                                                                                                                      'authority': 'seller',
                                                                                                                                                                                      'sensitive_response': True,
                                                                                                                                                                                      'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryChallanDocument'): {'read_only': True,
                                                                                                                                                 'rate': 2.0,
                                                                                                                                                 'burst': 6,
                                                                                                                                                 'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#getDeliveryChallanDocument '
                                                                                                                                                                 'usage '
                                                                                                                                                                 'plan',
                                                                                                                                                 'authority': 'seller',
                                                                                                                                                 'sensitive_response': True,
                                                                                                                                                 'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryWindowOptions'): {'read_only': True,
                                                                                                                                               'rate': 2.0,
                                                                                                                                               'burst': 30,
                                                                                                                                               'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listDeliveryWindowOptions '
                                                                                                                                                               'usage '
                                                                                                                                                               'plan',
                                                                                                                                               'authority': 'seller',
                                                                                                                                               'sensitive_response': True,
                                                                                                                                               'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryWindowOptions'): {'read_only': False,
                                                                                                                                                'rate': 2.0,
                                                                                                                                                'burst': 30,
                                                                                                                                                'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#generateDeliveryWindowOptions '
                                                                                                                                                                'usage '
                                                                                                                                                                'plan',
                                                                                                                                                'authority': 'seller',
                                                                                                                                                'sensitive_response': True,
                                                                                                                                                'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryWindowOptions/{deliveryWindowOptionId}/confirmation'): {'read_only': False,
                                                                                                                                                                                      'rate': 2.0,
                                                                                                                                                                                      'burst': 30,
                                                                                                                                                                                      'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#confirmDeliveryWindowOptions '
                                                                                                                                                                                                      'usage '
                                                                                                                                                                                                      'plan',
                                                                                                                                                                                      'authority': 'seller',
                                                                                                                                                                                      'sensitive_response': True,
                                                                                                                                                                                      'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/name'): {'read_only': False,
                                                                                                                              'rate': 2.0,
                                                                                                                              'burst': 30,
                                                                                                                              'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#updateShipmentName '
                                                                                                                                              'usage '
                                                                                                                                              'plan',
                                                                                                                              'authority': 'seller',
                                                                                                                              'sensitive_response': True,
                                                                                                                              'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/pallets'): {'read_only': True,
                                                                                                                                 'rate': 2.0,
                                                                                                                                 'burst': 30,
                                                                                                                                 'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listShipmentPallets '
                                                                                                                                                 'usage '
                                                                                                                                                 'plan',
                                                                                                                                 'authority': 'seller',
                                                                                                                                 'sensitive_response': True,
                                                                                                                                 'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentCancellation'): {'read_only': False,
                                                                                                                                                         'rate': 0.1,
                                                                                                                                                         'burst': 1,
                                                                                                                                                         'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#cancelSelfShipAppointment '
                                                                                                                                                                         '(conservative '
                                                                                                                                                                         'fallback: '
                                                                                                                                                                         'no '
                                                                                                                                                                         'documented '
                                                                                                                                                                         'rate/burst)',
                                                                                                                                                         'authority': 'seller',
                                                                                                                                                         'sensitive_response': True,
                                                                                                                                                         'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentSlots'): {'read_only': True,
                                                                                                                                                  'rate': 0.1,
                                                                                                                                                  'burst': 1,
                                                                                                                                                  'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#getSelfShipAppointmentSlots '
                                                                                                                                                                  '(conservative '
                                                                                                                                                                  'fallback: '
                                                                                                                                                                  'no '
                                                                                                                                                                  'documented '
                                                                                                                                                                  'rate/burst)',
                                                                                                                                                  'authority': 'seller',
                                                                                                                                                  'sensitive_response': True,
                                                                                                                                                  'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentSlots'): {'read_only': False,
                                                                                                                                                   'rate': 0.1,
                                                                                                                                                   'burst': 1,
                                                                                                                                                   'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#generateSelfShipAppointmentSlots '
                                                                                                                                                                   '(conservative '
                                                                                                                                                                   'fallback: '
                                                                                                                                                                   'no '
                                                                                                                                                                   'documented '
                                                                                                                                                                   'rate/burst)',
                                                                                                                                                   'authority': 'seller',
                                                                                                                                                   'sensitive_response': True,
                                                                                                                                                   'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentSlots/{slotId}/schedule'): {'read_only': False,
                                                                                                                                                                     'rate': 0.1,
                                                                                                                                                                     'burst': 1,
                                                                                                                                                                     'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#scheduleSelfShipAppointment '
                                                                                                                                                                                     '(conservative '
                                                                                                                                                                                     'fallback: '
                                                                                                                                                                                     'no '
                                                                                                                                                                                     'documented '
                                                                                                                                                                                     'rate/burst)',
                                                                                                                                                                     'authority': 'seller',
                                                                                                                                                                     'sensitive_response': True,
                                                                                                                                                                     'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/sourceAddress'): {'read_only': False,
                                                                                                                                       'rate': 2.0,
                                                                                                                                       'burst': 30,
                                                                                                                                       'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#updateShipmentSourceAddress '
                                                                                                                                                       'usage '
                                                                                                                                                       'plan',
                                                                                                                                       'authority': 'seller',
                                                                                                                                       'sensitive_response': True,
                                                                                                                                       'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/trackingDetails'): {'read_only': False,
                                                                                                                                         'rate': 2.0,
                                                                                                                                         'burst': 2,
                                                                                                                                         'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#updateShipmentTrackingDetails '
                                                                                                                                                         'usage '
                                                                                                                                                         'plan',
                                                                                                                                         'authority': 'seller',
                                                                                                                                         'sensitive_response': True,
                                                                                                                                         'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/transportationOptions'): {'read_only': True,
                                                                                                                        'rate': 2.0,
                                                                                                                        'burst': 6,
                                                                                                                        'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listTransportationOptions '
                                                                                                                                        'usage '
                                                                                                                                        'plan',
                                                                                                                        'authority': 'seller',
                                                                                                                        'sensitive_response': True,
                                                                                                                        'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/transportationOptions'): {'read_only': False,
                                                                                                                         'rate': 2.0,
                                                                                                                         'burst': 2,
                                                                                                                         'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#generateTransportationOptions '
                                                                                                                                         'usage '
                                                                                                                                         'plan',
                                                                                                                         'authority': 'seller',
                                                                                                                         'sensitive_response': True,
                                                                                                                         'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/transportationOptions/confirmation'): {'read_only': False,
                                                                                                                                      'rate': 2.0,
                                                                                                                                      'burst': 2,
                                                                                                                                      'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#confirmTransportationOptions '
                                                                                                                                                      'usage '
                                                                                                                                                      'plan',
                                                                                                                                      'authority': 'seller',
                                                                                                                                      'sensitive_response': True,
                                                                                                                                      'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/items/compliance'): {'read_only': True,
                                                                                      'rate': 2.0,
                                                                                      'burst': 6,
                                                                                      'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listItemComplianceDetails '
                                                                                                      'usage plan',
                                                                                      'authority': 'seller',
                                                                                      'sensitive_response': True,
                                                                                      'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'PUT /inbound/fba/2024-03-20/items/compliance'): {'read_only': False,
                                                                                      'rate': 2.0,
                                                                                      'burst': 6,
                                                                                      'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#updateItemComplianceDetails '
                                                                                                      'usage plan',
                                                                                      'authority': 'seller',
                                                                                      'sensitive_response': True,
                                                                                      'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/items/labels'): {'read_only': False,
                                                                                   'rate': 2.0,
                                                                                   'burst': 30,
                                                                                   'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#createMarketplaceItemLabels '
                                                                                                   'usage plan',
                                                                                   'authority': 'seller',
                                                                                   'sensitive_response': True,
                                                                                   'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/items/prepDetails'): {'read_only': True,
                                                                                       'rate': 0.1,
                                                                                       'burst': 1,
                                                                                       'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listPrepDetails '
                                                                                                       '(conservative '
                                                                                                       'fallback: no '
                                                                                                       'documented '
                                                                                                       'rate/burst)',
                                                                                       'authority': 'seller',
                                                                                       'sensitive_response': True,
                                                                                       'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/items/prepDetails'): {'read_only': False,
                                                                                        'rate': 2.0,
                                                                                        'burst': 30,
                                                                                        'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#setPrepDetails '
                                                                                                        'usage plan',
                                                                                        'authority': 'seller',
                                                                                        'sensitive_response': True,
                                                                                        'response_mode': 'redacted'},
 ('seller_api_fulfillment_outbound', 'POST /fulfillment/outbound/2026-07-04/previews'): {'read_only': True,
                                                                                         'rate': 2.0,
                                                                                         'burst': 30,
                                                                                         'quota_source': 'docs/references/official_models/fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json#getOrderPreview '
                                                                                                         'usage plan',
                                                                                         'authority': 'seller',
                                                                                         'sensitive_response': True,
                                                                                         'response_mode': 'redacted'},
 ('seller_api_fulfillment_outbound', 'POST /fulfillment/outbound/2026-07-04/offers'): {'read_only': True,
                                                                                       'rate': 5.0,
                                                                                       'burst': 30,
                                                                                       'quota_source': 'docs/references/official_models/fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json#getOffers '
                                                                                                       'usage plan',
                                                                                       'authority': 'seller',
                                                                                       'sensitive_response': True,
                                                                                       'response_mode': 'redacted'},
 ('seller_api_fulfillment_outbound', 'PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/cancel'): {'read_only': False,
                                                                                                       'rate': 2.0,
                                                                                                       'burst': 30,
                                                                                                       'quota_source': 'docs/references/official_models/fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json#cancelOrder '
                                                                                                                       'usage '
                                                                                                                       'plan',
                                                                                                       'authority': 'seller',
                                                                                                       'sensitive_response': True,
                                                                                                       'response_mode': 'redacted'},
 ('seller_api_fulfillment_outbound', 'PUT /fulfillment/outbound/2026-07-04/orders/{orderId}'): {'read_only': False,
                                                                                                'rate': 2.0,
                                                                                                'burst': 30,
                                                                                                'quota_source': 'docs/references/official_models/fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json#updateOrder '
                                                                                                                'usage '
                                                                                                                'plan',
                                                                                                'authority': 'seller',
                                                                                                'sensitive_response': True,
                                                                                                'response_mode': 'redacted'},
 ('seller_api_fulfillment_outbound', 'PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/status'): {'read_only': False,
                                                                                                       'rate': 2.0,
                                                                                                       'burst': 30,
                                                                                                       'quota_source': 'docs/references/official_models/fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json#updateOrderStatus '
                                                                                                                           'usage plan',
                                                                                                       'authority': 'seller',
                                                                                                       'sensitive_response': True,
                                                                                                       'response_mode': 'redacted',
                                                                                                       'readback': {'operation_key': 'GET /fulfillment/outbound/2026-07-04/orders/{orderId}',
                                                                                                                    'path_bindings': {'orderId': 'path.orderId'},
                                                                                                                    'query_bindings': {}},
                                                                                                       'notes': '329 group A: update a fulfillment order status (204, no content). Readback via getOrder is observation only; live use needs the Amazon Fulfillment role plus per-action approval.'},
 ('seller_api_fulfillment_outbound', 'PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/packages/{packageId}'): {'read_only': False,
                                                                                                                    'rate': 2.0,
                                                                                                                    'burst': 30,
                                                                                                                    'quota_source': 'docs/references/official_models/fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json#updatePackage '
                                                                                                                                        'usage plan',
                                                                                                                    'authority': 'seller',
                                                                                                                    'sensitive_response': True,
                                                                                                                    'response_mode': 'redacted',
                                                                                                                    'readback': {'operation_key': 'GET /fulfillment/outbound/2026-07-04/orders/{orderId}',
                                                                                                                                 'path_bindings': {'orderId': 'path.orderId'},
                                                                                                                                 'query_bindings': {}},
                                                                                                                    'notes': '329 group A: update one package in a fulfillment order (204, no content). NOT External Fulfillment updatePackage (different API, same name). Readback via getOrder is observation only; the operator compares the package inside the returned order. Live use needs the Amazon Fulfillment role plus per-action approval.'},
 ('seller_api_fulfillment_outbound', 'POST /fulfillment/outbound/2026-07-04/orders'): {'read_only': False,
                                                                                       'rate': 2.0,
                                                                                       'burst': 30,
                                                                                       'quota_source': 'docs/references/official_models/fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json#createOrder '
                                                                                                       'usage plan',
                                                                                       'authority': 'seller',
                                                                                       'sensitive_response': True,
                                                                                       'response_mode': 'redacted'},
 ('seller_api_fulfillment_outbound', 'GET /fulfillment/outbound/2026-07-04/orders'): {'read_only': True,
                                                                                      'rate': 2.0,
                                                                                      'burst': 30,
                                                                                      'quota_source': 'docs/references/official_models/fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json#listOrders '
                                                                                                      'usage plan',
                                                                                      'authority': 'seller',
                                                                                      'sensitive_response': True,
                                                                                      'response_mode': 'redacted'},
 ('seller_api_fulfillment_outbound', 'GET /fulfillment/outbound/2026-07-04/orders/{orderId}'): {'read_only': True,
                                                                                              'rate': 2.0,
                                                                                              'burst': 30,
                                                                                              'quota_source': 'docs/references/official_models/fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json#getOrder '
                                                                                                              'usage plan',
                                                                                              'authority': 'seller',
                                                                                              'sensitive_response': True,
                                                                                              'response_mode': 'redacted'},
 ('seller_api_merchant_fulfillment', 'POST /mfn/v0/eligibleShippingServices'): {'read_only': True,
                                                                                'rate': 6.0,
                                                                                'burst': 12,
                                                                                'quota_source': 'docs/references/official_models/merchant-fulfillment-api-model/merchantFulfillmentV0.json#getEligibleShipmentServices '
                                                                                                'usage plan',
                                                                                'authority': 'seller',
                                                                                'sensitive_response': True,
                                                                                'response_mode': 'redacted'},
 ('seller_api_merchant_fulfillment', 'GET /mfn/v0/shipments/{shipmentId}'): {'read_only': True,
                                                                             'rate': 1.0,
                                                                             'burst': 1,
                                                                             'quota_source': 'docs/references/official_models/merchant-fulfillment-api-model/merchantFulfillmentV0.json#getShipment '
                                                                                             'usage plan',
                                                                             'authority': 'seller',
                                                                             'sensitive_response': True,
                                                                             'response_mode': 'redacted'},
 ('seller_api_merchant_fulfillment', 'DELETE /mfn/v0/shipments/{shipmentId}'): {'read_only': False,
                                                                                'rate': 1.0,
                                                                                'burst': 1,
                                                                                'quota_source': 'docs/references/official_models/merchant-fulfillment-api-model/merchantFulfillmentV0.json#cancelShipment '
                                                                                                'usage plan',
                                                                                'authority': 'seller',
                                                                                'sensitive_response': True,
                                                                                'response_mode': 'redacted',
                                                                                'readback': {'operation_key': 'GET '
                                                                                                              '/mfn/v0/shipments/{shipmentId}',
                                                                                             'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                             'query_bindings': {}}},
 ('seller_api_merchant_fulfillment', 'POST /mfn/v0/shipments'): {'read_only': False,
                                                                 'rate': 2.0,
                                                                 'burst': 2,
                                                                 'quota_source': 'docs/references/official_models/merchant-fulfillment-api-model/merchantFulfillmentV0.json#createShipment '
                                                                                 'usage plan',
                                                                 'authority': 'seller',
                                                                 'sensitive_response': True,
                                                                 'response_mode': 'redacted',
                                                                 'readback': {'operation_key': 'GET '
                                                                                               '/mfn/v0/shipments/{shipmentId}',
                                                                              'path_bindings': {'shipmentId': 'response.payload.ShipmentId'},
                                                                              'query_bindings': {}}},
 ('seller_api_merchant_fulfillment', 'POST /mfn/v0/additionalSellerInputs'): {'read_only': True,
                                                                              'rate': 1.0,
                                                                              'burst': 1,
                                                                              'quota_source': 'docs/references/official_models/merchant-fulfillment-api-model/merchantFulfillmentV0.json#getAdditionalSellerInputs '
                                                                                              'usage plan',
                                                                              'authority': 'seller',
                                                                              'sensitive_response': True,
                                                                              'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v1/shipments'): {'read_only': False,
                                                          'rate': 5.0,
                                                          'burst': 15,
                                                          'quota_source': 'docs/references/official_models/shipping-api-model/shipping.json#createShipment '
                                                                          'usage plan',
                                                          'authority': 'seller',
                                                          'sensitive_response': True,
                                                          'response_mode': 'redacted',
                                                          'readback': {'operation_key': 'GET '
                                                                                        '/shipping/v1/shipments/{shipmentId}',
                                                                       'path_bindings': {'shipmentId': 'response.payload.shipmentId'},
                                                                       'query_bindings': {}}},
 ('seller_api_shipping', 'GET /shipping/v1/shipments/{shipmentId}'): {'read_only': True,
                                                                      'rate': 5.0,
                                                                      'burst': 15,
                                                                      'quota_source': 'docs/references/official_models/shipping-api-model/shipping.json#getShipment '
                                                                                      'usage plan',
                                                                      'authority': 'seller',
                                                                      'sensitive_response': True,
                                                                      'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v1/shipments/{shipmentId}/cancel'): {'read_only': False,
                                                                              'rate': 5.0,
                                                                              'burst': 15,
                                                                              'quota_source': 'docs/references/official_models/shipping-api-model/shipping.json#cancelShipment '
                                                                                              'usage plan',
                                                                              'authority': 'seller',
                                                                              'sensitive_response': True,
                                                                              'response_mode': 'redacted',
                                                                              'readback': {'operation_key': 'GET '
                                                                                                            '/shipping/v1/shipments/{shipmentId}',
                                                                                           'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                           'query_bindings': {}}},
 ('seller_api_shipping', 'POST /shipping/v1/shipments/{shipmentId}/purchaseLabels'): {'read_only': False,
                                                                                      'rate': 5.0,
                                                                                      'burst': 15,
                                                                                      'quota_source': 'docs/references/official_models/shipping-api-model/shipping.json#purchaseLabels '
                                                                                                      'usage plan',
                                                                                      'authority': 'seller',
                                                                                      'sensitive_response': True,
                                                                                      'response_mode': 'redacted',
                                                                                      'readback': {'operation_key': 'GET '
                                                                                                                    '/shipping/v1/shipments/{shipmentId}',
                                                                                                   'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                                   'query_bindings': {}}},
 ('seller_api_shipping', 'POST /shipping/v1/shipments/{shipmentId}/containers/{trackingId}/label'): {'read_only': True,
                                                                                                     'rate': 5.0,
                                                                                                     'burst': 15,
                                                                                                     'quota_source': 'docs/references/official_models/shipping-api-model/shipping.json#retrieveShippingLabel '
                                                                                                                     'usage '
                                                                                                                     'plan',
                                                                                                     'authority': 'seller',
                                                                                                     'sensitive_response': True,
                                                                                                     'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v1/purchaseShipment'): {'read_only': False,
                                                                 'rate': 5.0,
                                                                 'burst': 15,
                                                                 'quota_source': 'docs/references/official_models/shipping-api-model/shipping.json#purchaseShipment '
                                                                                 'usage plan',
                                                                 'authority': 'seller',
                                                                 'sensitive_response': True,
                                                                 'response_mode': 'redacted',
                                                                 'readback': {'operation_key': 'GET '
                                                                                               '/shipping/v1/shipments/{shipmentId}',
                                                                              'path_bindings': {'shipmentId': 'response.payload.shipmentId'},
                                                                              'query_bindings': {}}},
 ('seller_api_shipping', 'POST /shipping/v1/rates'): {'read_only': True,
                                                      'rate': 5.0,
                                                      'burst': 15,
                                                      'quota_source': 'docs/references/official_models/shipping-api-model/shipping.json#getRates '
                                                                      'usage plan',
                                                      'authority': 'seller',
                                                      'sensitive_response': True,
                                                      'response_mode': 'redacted'},
 ('seller_api_shipping', 'GET /shipping/v1/account'): {'read_only': True,
                                                       'rate': 5.0,
                                                       'burst': 15,
                                                       'quota_source': 'docs/references/official_models/shipping-api-model/shipping.json#getAccount '
                                                                       'usage plan',
                                                       'authority': 'seller',
                                                       'sensitive_response': True,
                                                       'response_mode': 'redacted'},
 ('seller_api_shipping', 'GET /shipping/v1/tracking/{trackingId}'): {'read_only': True,
                                                                     'rate': 1.0,
                                                                     'burst': 1,
                                                                     'quota_source': 'docs/references/official_models/shipping-api-model/shipping.json#getTrackingInformation '
                                                                                     'usage plan',
                                                                     'authority': 'seller',
                                                                     'sensitive_response': True,
                                                                     'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v2/shipments/rates'): {'read_only': True,
                                                                'rate': 80.0,
                                                                'burst': 100,
                                                                'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#getRates '
                                                                                'usage plan',
                                                                'authority': 'seller',
                                                                'sensitive_response': True,
                                                                'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v2/shipments/directPurchase'): {'read_only': False,
                                                                         'rate': 80.0,
                                                                         'burst': 100,
                                                                         'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#directPurchaseShipment '
                                                                                         'usage plan',
                                                                         'authority': 'seller',
                                                                         'sensitive_response': True,
                                                                         'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v2/shipments'): {'read_only': False,
                                                          'rate': 80.0,
                                                          'burst': 100,
                                                          'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#purchaseShipment '
                                                                          'usage plan',
                                                          'authority': 'seller',
                                                          'sensitive_response': True,
                                                          'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v2/oneClickShipment'): {'read_only': False,
                                                                 'rate': 80.0,
                                                                 'burst': 100,
                                                                 'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#oneClickShipment '
                                                                                 'usage plan',
                                                                 'authority': 'seller',
                                                                 'sensitive_response': True,
                                                                 'response_mode': 'redacted'},
 ('seller_api_shipping', 'GET /shipping/v2/tracking'): {'read_only': True,
                                                        'rate': 80.0,
                                                        'burst': 100,
                                                        'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#getTracking '
                                                                        'usage plan',
                                                        'authority': 'seller',
                                                        'sensitive_response': True,
                                                        'response_mode': 'redacted'},
 ('seller_api_shipping', 'GET /shipping/v2/shipments/{shipmentId}/documents'): {'read_only': True,
                                                                                'rate': 80.0,
                                                                                'burst': 100,
                                                                                'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#getShipmentDocuments '
                                                                                                'usage plan',
                                                                                'authority': 'seller',
                                                                                'sensitive_response': True,
                                                                                'response_mode': 'redacted'},
 ('seller_api_shipping', 'PUT /shipping/v2/shipments/{shipmentId}/cancel'): {'read_only': False,
                                                                             'rate': 80.0,
                                                                             'burst': 100,
                                                                             'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#cancelShipment '
                                                                                             'usage plan',
                                                                             'authority': 'seller',
                                                                             'sensitive_response': True,
                                                                             'response_mode': 'redacted'},
 ('seller_api_shipping', 'GET /shipping/v2/shipments/additionalInputs/schema'): {'read_only': True,
                                                                                 'rate': 80.0,
                                                                                 'burst': 100,
                                                                                 'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#getAdditionalInputs '
                                                                                                 'usage plan',
                                                                                 'authority': 'seller',
                                                                                 'sensitive_response': True,
                                                                                 'response_mode': 'redacted'},
 ('seller_api_shipping', 'GET /shipping/v2/carrierAccountFormInputs'): {'read_only': True,
                                                                        'rate': 80.0,
                                                                        'burst': 100,
                                                                        'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#getCarrierAccountFormInputs '
                                                                                        'usage plan',
                                                                        'authority': 'seller',
                                                                        'sensitive_response': True,
                                                                        'response_mode': 'redacted'},
 ('seller_api_shipping', 'PUT /shipping/v2/carrierAccounts'): {'read_only': True,
                                                               'rate': 80.0,
                                                               'burst': 100,
                                                               'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#getCarrierAccounts '
                                                                               'usage plan',
                                                               'authority': 'seller',
                                                               'sensitive_response': True,
                                                               'response_mode': 'redacted'},
 ('seller_api_shipping', 'PUT /shipping/v2/carrierAccounts/{carrierId}'): {'read_only': False,
                                                                           'rate': 80.0,
                                                                           'burst': 100,
                                                                           'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#linkCarrierAccount '
                                                                                           'usage plan',
                                                                           'authority': 'seller',
                                                                           'sensitive_response': True,
                                                                           'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v2/carrierAccounts/{carrierId}'): {'read_only': False,
                                                                            'rate': 5.0,
                                                                            'burst': 10,
                                                                            'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#linkCarrierAccount '
                                                                                            'usage plan',
                                                                            'authority': 'seller',
                                                                            'sensitive_response': True,
                                                                            'response_mode': 'redacted'},
 ('seller_api_shipping', 'PUT /shipping/v2/carrierAccounts/{carrierId}/unlink'): {'read_only': False,
                                                                                  'rate': 80.0,
                                                                                  'burst': 100,
                                                                                  'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#unlinkCarrierAccount '
                                                                                                  'usage plan',
                                                                                  'authority': 'seller',
                                                                                  'sensitive_response': True,
                                                                                  'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v2/collectionForms'): {'read_only': False,
                                                                'rate': 80.0,
                                                                'burst': 100,
                                                                'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#generateCollectionForm '
                                                                                'usage plan',
                                                                'authority': 'seller',
                                                                'sensitive_response': True,
                                                                'response_mode': 'redacted'},
 ('seller_api_shipping', 'PUT /shipping/v2/collectionForms/history'): {'read_only': True,
                                                                       'rate': 80.0,
                                                                       'burst': 100,
                                                                       'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#getCollectionFormHistory '
                                                                                       'usage plan',
                                                                       'authority': 'seller',
                                                                       'sensitive_response': True,
                                                                       'response_mode': 'redacted'},
 ('seller_api_shipping', 'PUT /shipping/v2/unmanifestedShipments'): {'read_only': True,
                                                                     'rate': 80.0,
                                                                     'burst': 100,
                                                                     'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#getUnmanifestedShipments '
                                                                                     'usage plan',
                                                                     'authority': 'seller',
                                                                     'sensitive_response': True,
                                                                     'response_mode': 'redacted'},
 ('seller_api_shipping', 'GET /shipping/v2/collectionForms/{collectionFormId}'): {'read_only': True,
                                                                                  'rate': 80.0,
                                                                                  'burst': 100,
                                                                                  'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#getCollectionForm '
                                                                                                  'usage plan',
                                                                                  'authority': 'seller',
                                                                                  'sensitive_response': True,
                                                                                  'response_mode': 'redacted'},
 ('seller_api_shipping', 'GET /shipping/v2/accessPoints'): {'read_only': True,
                                                            'rate': 80.0,
                                                            'burst': 100,
                                                            'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#getAccessPoints '
                                                                            'usage plan',
                                                            'authority': 'seller',
                                                            'sensitive_response': True,
                                                            'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v2/ndrFeedback'): {'read_only': False,
                                                            'rate': 80.0,
                                                            'burst': 100,
                                                            'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#submitNdrFeedback '
                                                                            'usage plan',
                                                            'authority': 'seller',
                                                            'sensitive_response': True,
                                                            'response_mode': 'redacted'},
 ('seller_api_shipping', 'POST /shipping/v2/claims'): {'read_only': False,
                                                       'rate': 80.0,
                                                       'burst': 100,
                                                       'quota_source': 'docs/references/official_models/shipping-api-model/shippingV2.json#createClaim '
                                                                       'usage plan',
                                                       'authority': 'seller',
                                                       'sensitive_response': True,
                                                       'response_mode': 'redacted'},
 ('seller_api_supply_sources', 'GET /supplySources/2020-07-01/supplySources'): {'read_only': True,
                                                                                'rate': 0.1,
                                                                                'burst': 1,
                                                                                'quota_source': 'docs/references/official_models/supply-sources-api-model/supplySources_2020-07-01.json#getSupplySources '
                                                                                                '(conservative '
                                                                                                'fallback: no '
                                                                                                'documented '
                                                                                                'rate/burst)',
                                                                                'authority': 'seller',
                                                                                'sensitive_response': True,
                                                                                'response_mode': 'redacted'},
 ('seller_api_supply_sources', 'POST /supplySources/2020-07-01/supplySources'): {'read_only': False,
                                                                                 'rate': 0.1,
                                                                                 'burst': 1,
                                                                                 'quota_source': 'docs/references/official_models/supply-sources-api-model/supplySources_2020-07-01.json#createSupplySource '
                                                                                                 '(conservative '
                                                                                                 'fallback: no '
                                                                                                 'documented '
                                                                                                 'rate/burst)',
                                                                                 'authority': 'seller',
                                                                                 'sensitive_response': True,
                                                                                 'response_mode': 'redacted',
                                                                                 'readback': {'operation_key': 'GET '
                                                                                                               '/supplySources/2020-07-01/supplySources/{supplySourceId}',
                                                                                              'path_bindings': {'supplySourceId': 'response.supplySourceId'},
                                                                                              'query_bindings': {}}},
 ('seller_api_supply_sources', 'GET /supplySources/2020-07-01/supplySources/{supplySourceId}'): {'read_only': True,
                                                                                                 'rate': 0.1,
                                                                                                 'burst': 1,
                                                                                                 'quota_source': 'docs/references/official_models/supply-sources-api-model/supplySources_2020-07-01.json#getSupplySource '
                                                                                                                 '(conservative '
                                                                                                                 'fallback: '
                                                                                                                 'no '
                                                                                                                 'documented '
                                                                                                                 'rate/burst)',
                                                                                                 'authority': 'seller',
                                                                                                 'sensitive_response': True,
                                                                                                 'response_mode': 'redacted'},
 ('seller_api_supply_sources', 'PUT /supplySources/2020-07-01/supplySources/{supplySourceId}'): {'read_only': False,
                                                                                                 'rate': 0.1,
                                                                                                 'burst': 1,
                                                                                                 'quota_source': 'docs/references/official_models/supply-sources-api-model/supplySources_2020-07-01.json#updateSupplySource '
                                                                                                                 '(conservative '
                                                                                                                 'fallback: '
                                                                                                                 'no '
                                                                                                                 'documented '
                                                                                                                 'rate/burst)',
                                                                                                 'authority': 'seller',
                                                                                                 'sensitive_response': True,
                                                                                                 'response_mode': 'redacted',
                                                                                                 'readback': {'operation_key': 'GET '
                                                                                                                               '/supplySources/2020-07-01/supplySources/{supplySourceId}',
                                                                                                              'path_bindings': {'supplySourceId': 'path.supplySourceId'},
                                                                                                              'query_bindings': {}}},
 ('seller_api_supply_sources', 'DELETE /supplySources/2020-07-01/supplySources/{supplySourceId}'): {'read_only': False,
                                                                                                    'rate': 0.1,
                                                                                                    'burst': 1,
                                                                                                    'quota_source': 'docs/references/official_models/supply-sources-api-model/supplySources_2020-07-01.json#archiveSupplySource '
                                                                                                                    '(conservative '
                                                                                                                    'fallback: '
                                                                                                                    'no '
                                                                                                                    'documented '
                                                                                                                    'rate/burst)',
                                                                                                    'authority': 'seller',
                                                                                                    'sensitive_response': True,
                                                                                                    'response_mode': 'redacted',
                                                                                                    'readback': {'operation_key': 'GET '
                                                                                                                                  '/supplySources/2020-07-01/supplySources/{supplySourceId}',
                                                                                                                 'path_bindings': {'supplySourceId': 'path.supplySourceId'},
                                                                                                                 'query_bindings': {}}},
 ('seller_api_supply_sources', 'PUT /supplySources/2020-07-01/supplySources/{supplySourceId}/status'): {'read_only': False,
                                                                                                        'rate': 0.1,
                                                                                                        'burst': 1,
                                                                                                        'quota_source': 'docs/references/official_models/supply-sources-api-model/supplySources_2020-07-01.json#updateSupplySourceStatus '
                                                                                                                        '(conservative '
                                                                                                                        'fallback: '
                                                                                                                        'no '
                                                                                                                        'documented '
                                                                                                                        'rate/burst)',
                                                                                                        'authority': 'seller',
                                                                                                        'sensitive_response': True,
                                                                                                        'response_mode': 'redacted',
                                                                                                        'readback': {'operation_key': 'GET '
                                                                                                                                      '/supplySources/2020-07-01/supplySources/{supplySourceId}',
                                                                                                                     'path_bindings': {'supplySourceId': 'path.supplySourceId'},
                                                                                                                     'query_bindings': {}}},
 ('seller_api_tracking', 'GET /tracking/2026-01-30/shipments/track'): {'read_only': True,
                                                                       'rate': 0.1,
                                                                       'burst': 1,
                                                                       'quota_source': 'docs/references/official_models/tracking-api-model/tracking_2026-01-30.json#getShipmentTracking '
                                                                                       '(conservative fallback: no '
                                                                                       'documented rate/burst)',
                                                                       'authority': 'seller',
                                                                       'sensitive_response': True,
                                                                       'response_mode': 'redacted'},
 ('seller_api_fba_inventory', 'GET /fba/inventory/v1/summaries'): {'read_only': True,
                                                                  'rate': 2.0,
                                                                  'burst': 2,
                                                                  'quota_source': 'docs/references/official_models/fba-inventory-api-model/fbaInventory.json#getInventorySummaries '
                                                                                  'usage plan',
                                                                  'authority': 'seller',
                                                                  'sensitive_response': True,
                                                                  'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans'): {'read_only': True,
                                                                                 'rate': 2.0,
                                                                                 'burst': 6,
                                                                                 'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listInboundPlans '
                                                                                                 'usage plan',
                                                                                 'authority': 'seller',
                                                                                 'sensitive_response': True,
                                                                                 'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}'): {'read_only': True,
                                                                                                 'rate': 2.0,
                                                                                                 'burst': 6,
                                                                                                 'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#getInboundPlan '
                                                                                                                 'usage plan',
                                                                                                 'authority': 'seller',
                                                                                                 'sensitive_response': True,
                                                                                                 'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/items'): {'read_only': True,
                                                                                                       'rate': 2.0,
                                                                                                       'burst': 6,
                                                                                                       'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listInboundPlanItems '
                                                                                                                       'usage plan',
                                                                                                       'authority': 'seller',
                                                                                                       'sensitive_response': True,
                                                                                                       'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}'): {'read_only': True,
                                                                                                                       'rate': 2.0,
                                                                                                                       'burst': 6,
                                                                                                                       'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#getShipment '
                                                                                                                                       'usage plan',
                                                                                                                       'authority': 'seller',
                                                                                                                       'sensitive_response': True,
                                                                                                                       'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/items'): {'read_only': True,
                                                                                                                             'rate': 2.0,
                                                                                                                             'burst': 30,
                                                                                                                             'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#listShipmentItems '
                                                                                                                                             'usage plan',
                                                                                                                             'authority': 'seller',
                                                                                                                             'sensitive_response': True,
                                                                                                                             'response_mode': 'redacted'},
 ('seller_api_fulfillment_inbound', 'GET /inbound/fba/2024-03-20/operations/{operationId}'): {'read_only': True,
                                                                                             'rate': 2.0,
                                                                                             'burst': 6,
                                                                                             'quota_source': 'docs/references/official_models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json#getInboundOperationStatus '
                                                                                                             'usage plan',
                                                                                             'authority': 'seller',
                                                                                             'sensitive_response': True,
                                                                                             'response_mode': 'redacted'}}
