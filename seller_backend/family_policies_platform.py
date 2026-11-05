"""Reviewed policies for platform, finance, communication and service operations.

Static entries are pinned to official model operation semantics, not HTTP verbs.
In particular listCases and both service capacity POSTs are read-only queries.
Readback is evidence to inspect, never an unconditional completion assertion.
Missing readbacks mean no exact retrieval exists in this family, not permission
for a write receipt to be presented as completed work. Response bodies can carry
PII, financial data, signed document URLs and upload credentials; all are redacted.
"""

POLICIES = {('seller_api_application_integrations', 'POST /appIntegrations/2024-04-01/notifications'): {'read_only': False,
                                                                                             'rate': 1.0,
                                                                                             'burst': 5,
                                                                                             'quota_source': 'docs/references/official_models/application-integrations-api-model/appIntegrations-2024-04-01.json#createNotification '
                                                                                                             'usage '
                                                                                                             'plan',
                                                                                             'authority': 'seller',
                                                                                             'sensitive_response': True,
                                                                                             'response_mode': 'redacted',
                                                                                             'constraints': ['Require '
                                                                                                             'explicit '
                                                                                                             'requested '
                                                                                                             'action '
                                                                                                             'and '
                                                                                                             'durable '
                                                                                                             'idempotency; '
                                                                                                             'never '
                                                                                                             'replay '
                                                                                                             'an '
                                                                                                             'uncertain '
                                                                                                             'write.',
                                                                                                             'Provider '
                                                                                                             'acceptance '
                                                                                                             'or '
                                                                                                             'a '
                                                                                                             'receipt '
                                                                                                             'is '
                                                                                                             'not '
                                                                                                             'proof '
                                                                                                             'of '
                                                                                                             'completed '
                                                                                                             'business '
                                                                                                             'effect.'],
                                                                                             'communication': True,
                                                                                             'notes': 'Create '
                                                                                                      'a '
                                                                                                      'notification '
                                                                                                      'for '
                                                                                                      'sellers '
                                                                                                      'in '
                                                                                                      'Seller '
                                                                                                      'Central.'},
 ('seller_api_application_integrations', 'POST /appIntegrations/2024-04-01/notifications/deletion'): {'read_only': False,
                                                                                                      'rate': 1.0,
                                                                                                      'burst': 5,
                                                                                                      'quota_source': 'docs/references/official_models/application-integrations-api-model/appIntegrations-2024-04-01.json#deleteNotifications '
                                                                                                                      'usage '
                                                                                                                      'plan',
                                                                                                      'authority': 'seller',
                                                                                                      'sensitive_response': True,
                                                                                                      'response_mode': 'redacted',
                                                                                                      'constraints': ['Require '
                                                                                                                      'explicit '
                                                                                                                      'requested '
                                                                                                                      'action '
                                                                                                                      'and '
                                                                                                                      'durable '
                                                                                                                      'idempotency; '
                                                                                                                      'never '
                                                                                                                      'replay '
                                                                                                                      'an '
                                                                                                                      'uncertain '
                                                                                                                      'write.',
                                                                                                                      'Provider '
                                                                                                                      'acceptance '
                                                                                                                      'or '
                                                                                                                      'a '
                                                                                                                      'receipt '
                                                                                                                      'is '
                                                                                                                      'not '
                                                                                                                      'proof '
                                                                                                                      'of '
                                                                                                                      'completed '
                                                                                                                      'business '
                                                                                                                      'effect.'],
                                                                                                      'notes': 'Remove '
                                                                                                               'your '
                                                                                                               "application's "
                                                                                                               'notifications '
                                                                                                               'from '
                                                                                                               'the '
                                                                                                               'Appstore '
                                                                                                               'notifications '
                                                                                                               'dashboard.'},
 ('seller_api_application_integrations', 'POST /appIntegrations/2024-04-01/notifications/{notificationId}/feedback'): {'read_only': False,
                                                                                                                       'rate': 1.0,
                                                                                                                       'burst': 5,
                                                                                                                       'quota_source': 'docs/references/official_models/application-integrations-api-model/appIntegrations-2024-04-01.json#recordActionFeedback '
                                                                                                                                       'usage '
                                                                                                                                       'plan',
                                                                                                                       'authority': 'seller',
                                                                                                                       'sensitive_response': True,
                                                                                                                       'response_mode': 'redacted',
                                                                                                                       'constraints': ['Require '
                                                                                                                                       'explicit '
                                                                                                                                       'requested '
                                                                                                                                       'action '
                                                                                                                                       'and '
                                                                                                                                       'durable '
                                                                                                                                       'idempotency; '
                                                                                                                                       'never '
                                                                                                                                       'replay '
                                                                                                                                       'an '
                                                                                                                                       'uncertain '
                                                                                                                                       'write.',
                                                                                                                                       'Provider '
                                                                                                                                       'acceptance '
                                                                                                                                       'or '
                                                                                                                                       'a '
                                                                                                                                       'receipt '
                                                                                                                                       'is '
                                                                                                                                       'not '
                                                                                                                                       'proof '
                                                                                                                                       'of '
                                                                                                                                       'completed '
                                                                                                                                       'business '
                                                                                                                                       'effect.'],
                                                                                                                       'notes': 'Records '
                                                                                                                                'the '
                                                                                                                                "seller's "
                                                                                                                                'response '
                                                                                                                                'to '
                                                                                                                                'a '
                                                                                                                                'notification.'},
 ('seller_api_application_management', 'POST /applications/2023-11-30/clientSecret'): {'read_only': False,
                                                                                       'rate': 0.0167,
                                                                                       'burst': 1,
                                                                                       'quota_source': 'docs/references/official_models/application-management-api-model/application_2023-11-30.json#rotateApplicationClientSecret '
                                                                                                       'usage '
                                                                                                       'plan',
                                                                                       'authority': 'operator',
                                                                                       'sensitive_response': True,
                                                                                       'response_mode': 'redacted',
                                                                                       'grantless': True,
                                                                                       'constraints': ['Require '
                                                                                                       'explicit '
                                                                                                       'requested '
                                                                                                       'action '
                                                                                                       'and '
                                                                                                       'durable '
                                                                                                       'idempotency; '
                                                                                                       'never '
                                                                                                       'replay '
                                                                                                       'an '
                                                                                                       'uncertain '
                                                                                                       'write.',
                                                                                                       'Provider '
                                                                                                       'acceptance '
                                                                                                       'or a '
                                                                                                       'receipt '
                                                                                                       'is '
                                                                                                       'not '
                                                                                                       'proof '
                                                                                                       'of '
                                                                                                       'completed '
                                                                                                       'business '
                                                                                                       'effect.'],
                                                                                       'blocked_reason': 'Requires '
                                                                                                         'isolated '
                                                                                                         'application '
                                                                                                         'credential '
                                                                                                         'lifecycle, '
                                                                                                         'registered '
                                                                                                         'secure '
                                                                                                         'notification '
                                                                                                         'queue, '
                                                                                                         'secret '
                                                                                                         'installation, '
                                                                                                         'and '
                                                                                                         'rollback '
                                                                                                         'verification.',
                                                                                       'notes': 'Rotates '
                                                                                                'application '
                                                                                                'client '
                                                                                                'secrets for '
                                                                                                'a developer '
                                                                                                'application. '
                                                                                                'Developers '
                                                                                                'must '
                                                                                                'register a '
                                                                                                'destination '
                                                                                                'queue in '
                                                                                                'the '
                                                                                                'developer '
                                                                                                'console '
                                                                                                'before '
                                                                                                'calling '
                                                                                                'this '
                                                                                                'operation. '
                                                                                                'When this '
                                                                                                'operation '
                                                                                                'is called a '
                                                                                                'new client '
                                                                                                'secret is '
                                                                                                'generated '
                                                                                                'and sent to '
                                                                                                'the '
                                                                                                'developer-registered '
                                                                                                'queue. For '
                                                                                                'more '
                                                                                                'information, '
                                                                                                'refer to '
                                                                                                '[Rotate '
                                                                                                'your '
                                                                                                "application's "
                                                                                                'client '
                                                                                                'secret](https://developer-docs.amazon.com/sp-api/docs/rotate-your-application-client-secret).',
                                                                                       'grantless_scope': 'sellingpartnerapi::client_credential:rotation',
                                                                                       'grantless_scope_source': 'https://developer-docs.amazon.com/sp-api/docs/connecting-to-the-selling-partner-api '
                                                                                                                 '(verified '
                                                                                                                 '2026-10-28)'},
 ('seller_api_data_kiosk', 'GET /dataKiosk/2023-11-15/queries'): {'read_only': True,
                                                                  'rate': 0.0222,
                                                                  'burst': 10,
                                                                  'quota_source': 'docs/references/official_models/data-kiosk-api-model/dataKiosk_2023-11-15.json#getQueries '
                                                                                  'usage plan',
                                                                  'authority': 'seller',
                                                                  'sensitive_response': True,
                                                                  'response_mode': 'redacted',
                                                                  'notes': 'Returns details for the Data '
                                                                           'Kiosk queries that match the '
                                                                           'specified filters. See the '
                                                                           '`createQuery` operation for '
                                                                           'details about query retention.'},
 ('seller_api_data_kiosk', 'POST /dataKiosk/2023-11-15/queries'): {'read_only': False,
                                                                   'rate': 0.0167,
                                                                   'burst': 15,
                                                                   'quota_source': 'docs/references/official_models/data-kiosk-api-model/dataKiosk_2023-11-15.json#createQuery '
                                                                                   'usage plan',
                                                                   'authority': 'seller',
                                                                   'sensitive_response': True,
                                                                   'response_mode': 'redacted',
                                                                   'constraints': ['Require explicit '
                                                                                   'requested action and '
                                                                                   'durable idempotency; '
                                                                                   'never replay an '
                                                                                   'uncertain write.',
                                                                                   'Provider acceptance or a '
                                                                                   'receipt is not proof of '
                                                                                   'completed business '
                                                                                   'effect.'],
                                                                   'notes': 'Creates a Data Kiosk query '
                                                                            'request.',
                                                                   'readback': {'operation_key': 'GET '
                                                                                                 '/dataKiosk/2023-11-15/queries/{queryId}',
                                                                                'path_bindings': {'queryId': 'response.queryId'},
                                                                                'query_bindings': {}}},
 ('seller_api_data_kiosk', 'DELETE /dataKiosk/2023-11-15/queries/{queryId}'): {'read_only': False,
                                                                               'rate': 0.0222,
                                                                               'burst': 10,
                                                                               'quota_source': 'docs/references/official_models/data-kiosk-api-model/dataKiosk_2023-11-15.json#cancelQuery '
                                                                                               'usage plan',
                                                                               'authority': 'seller',
                                                                               'sensitive_response': True,
                                                                               'response_mode': 'redacted',
                                                                               'constraints': ['Require '
                                                                                               'explicit '
                                                                                               'requested '
                                                                                               'action and '
                                                                                               'durable '
                                                                                               'idempotency; '
                                                                                               'never replay '
                                                                                               'an uncertain '
                                                                                               'write.',
                                                                                               'Provider '
                                                                                               'acceptance '
                                                                                               'or a receipt '
                                                                                               'is not proof '
                                                                                               'of completed '
                                                                                               'business '
                                                                                               'effect.'],
                                                                               'notes': 'Cancels the query '
                                                                                        'specified by the '
                                                                                        '`queryId` '
                                                                                        'parameter. Only '
                                                                                        'queries with a '
                                                                                        'non-terminal '
                                                                                        '`processingStatus` '
                                                                                        '(`IN_QUEUE`, '
                                                                                        '`IN_PROGRESS`) can '
                                                                                        'be cancelled. '
                                                                                        'Cancelling a query '
                                                                                        'that already has a '
                                                                                        '`processingStatus` '
                                                                                        'of `CANCELLED` will '
                                                                                        'no-op. Cancelled '
                                                                                        'queries are '
                                                                                        'returned in '
                                                                                        'subsequent calls to '
                                                                                        'the `getQuery` and '
                                                                                        '`getQueries` '
                                                                                        'operations.',
                                                                               'readback': {'operation_key': 'GET '
                                                                                                             '/dataKiosk/2023-11-15/queries/{queryId}',
                                                                                            'path_bindings': {'queryId': 'path.queryId'},
                                                                                            'query_bindings': {}}},
 ('seller_api_data_kiosk', 'GET /dataKiosk/2023-11-15/queries/{queryId}'): {'read_only': True,
                                                                            'rate': 2.0,
                                                                            'burst': 15,
                                                                            'quota_source': 'docs/references/official_models/data-kiosk-api-model/dataKiosk_2023-11-15.json#getQuery '
                                                                                            'usage plan',
                                                                            'authority': 'seller',
                                                                            'sensitive_response': True,
                                                                            'response_mode': 'redacted',
                                                                            'notes': 'Returns query details '
                                                                                     'for the query '
                                                                                     'specified by the '
                                                                                     '`queryId` parameter. '
                                                                                     'See the `createQuery` '
                                                                                     'operation for details '
                                                                                     'about query '
                                                                                     'retention.'},
 ('seller_api_data_kiosk', 'GET /dataKiosk/2023-11-15/documents/{documentId}'): {'read_only': True,
                                                                                 'rate': 0.0167,
                                                                                 'burst': 15,
                                                                                 'quota_source': 'docs/references/official_models/data-kiosk-api-model/dataKiosk_2023-11-15.json#getDocument '
                                                                                                 'usage plan',
                                                                                 'authority': 'seller',
                                                                                 'sensitive_response': True,
                                                                                 'response_mode': 'redacted',
                                                                                 'notes': 'Returns the '
                                                                                          'information '
                                                                                          'required for '
                                                                                          'retrieving a Data '
                                                                                          "Kiosk document's "
                                                                                          'contents. See the '
                                                                                          '`createQuery` '
                                                                                          'operation for '
                                                                                          'details about '
                                                                                          'document '
                                                                                          'retention.'},
 ('seller_api_finance_remittance', 'GET /finances/remittances/2026-03-17/remittances'): {'read_only': True,
                                                                                         'rate': 0.1,
                                                                                         'burst': 1,
                                                                                         'quota_source': 'docs/references/official_models/finance-remittance-api-model/financeRemittance-2026-03-17.json#getRemittanceHeaders '
                                                                                                         'conservative '
                                                                                                         'fallback: '
                                                                                                         'model '
                                                                                                         'has '
                                                                                                         'no '
                                                                                                         'numeric '
                                                                                                         'usage '
                                                                                                         'plan',
                                                                                         'authority': 'seller',
                                                                                         'sensitive_response': True,
                                                                                         'response_mode': 'redacted',
                                                                                         'notes': 'Returns a '
                                                                                                  'list of '
                                                                                                  'remittance '
                                                                                                  'summaries '
                                                                                                  'for the '
                                                                                                  'specified '
                                                                                                  'Amazon '
                                                                                                  'store, '
                                                                                                  'filtered '
                                                                                                  'by date '
                                                                                                  'range. '
                                                                                                  'Results '
                                                                                                  'are '
                                                                                                  'paginated. '
                                                                                                  'SCOPE NOTE: Finance Remittance is vendor-only by API design. '
                                                                                                  'For seller accounts, payout submission via this surface is '
                                                                                                  'OUT OF SCOPE (Amazon returns 403; no role fixes this). '
                                                                                                  'Seller payout needs are covered via Seller Central payout '
                                                                                                  'settings plus Finance reads (seller_api_finances).'},
 ('seller_api_finance_remittance', 'GET /finances/remittances/2026-03-17/remittances/{uniquePaymentId}'): {'read_only': True,
                                                                                                           'rate': 0.1,
                                                                                                           'burst': 1,
                                                                                                           'quota_source': 'docs/references/official_models/finance-remittance-api-model/financeRemittance-2026-03-17.json#getRemittance '
                                                                                                                           'conservative '
                                                                                                                           'fallback: '
                                                                                                                           'model '
                                                                                                                           'has '
                                                                                                                           'no '
                                                                                                                           'numeric '
                                                                                                                           'usage '
                                                                                                                           'plan',
                                                                                                           'authority': 'seller',
                                                                                                           'sensitive_response': True,
                                                                                                           'response_mode': 'redacted',
                                                                                                           'notes': 'Returns '
                                                                                                                    'detailed '
                                                                                                                    'line '
                                                                                                                    'items '
                                                                                                                    'for '
                                                                                                                    'a '
                                                                                                                    'specific '
                                                                                                                    'remittance. '
                                                                                                                    'Results '
                                                                                                                    'are '
                                                                                                                    'paginated. '
                                                                                                                    'SCOPE NOTE: Finance Remittance is vendor-only by API design. '
                                                                                                                    'For seller accounts, payout submission via this surface is '
                                                                                                                    'OUT OF SCOPE (Amazon returns 403; no role fixes this). '
                                                                                                                    'Seller payout needs are covered via Seller Central payout '
                                                                                                                    'settings plus Finance reads (seller_api_finances).'},
 ('seller_api_finances', 'GET /finances/invoices/2026-06-25/invoices'): {'read_only': True,
                                                                         'rate': 0.1,
                                                                         'burst': 1,
                                                                         'quota_source': 'docs/references/official_models/finances-api-model/financesInvoices_2026-06-25.json#getInvoiceHeaders '
                                                                                         'conservative '
                                                                                         'fallback: model '
                                                                                         'has no numeric '
                                                                                         'usage plan',
                                                                         'authority': 'seller',
                                                                         'sensitive_response': True,
                                                                         'response_mode': 'redacted',
                                                                         'notes': 'Returns invoice headers '
                                                                                  'for all invoices matching '
                                                                                  'filters that you '
                                                                                  'specify.'},
 ('seller_api_finances', 'GET /finances/invoices/2026-06-25/invoices/{invoiceIdentifier}'): {'read_only': True,
                                                                                             'rate': 0.1,
                                                                                             'burst': 1,
                                                                                             'quota_source': 'docs/references/official_models/finances-api-model/financesInvoices_2026-06-25.json#getInvoice '
                                                                                                             'conservative '
                                                                                                             'fallback: '
                                                                                                             'model '
                                                                                                             'has '
                                                                                                             'no '
                                                                                                             'numeric '
                                                                                                             'usage '
                                                                                                             'plan',
                                                                                             'authority': 'seller',
                                                                                             'sensitive_response': True,
                                                                                             'response_mode': 'redacted',
                                                                                             'notes': 'Returns '
                                                                                                      'invoice '
                                                                                                      'details, '
                                                                                                      'including '
                                                                                                      'header '
                                                                                                      'and '
                                                                                                      'line '
                                                                                                      'items, '
                                                                                                      'for '
                                                                                                      'the '
                                                                                                      'specified '
                                                                                                      'invoice.'},
 ('seller_api_finances', 'GET /finances/2024-06-19/balances'): {'read_only': True,
                                                                'rate': 0.5,
                                                                'burst': 10,
                                                                'quota_source': 'docs/references/official_models/finances-api-model/finances_2024-06-19.json#listBalances '
                                                                                'usage plan',
                                                                'authority': 'seller',
                                                                'sensitive_response': True,
                                                                'response_mode': 'redacted',
                                                                'notes': 'Retrieve a balance. This balance '
                                                                         'can be a past balances at a '
                                                                         'specified date, or a current '
                                                                         'balance. Sub-balances are listed '
                                                                         'by account type and marketplace.'},
 ('seller_api_finances', 'GET /finances/2024-06-19/summary'): {'read_only': True,
                                                               'rate': 0.5,
                                                               'burst': 10,
                                                               'quota_source': 'docs/references/official_models/finances-api-model/finances_2024-06-19.json#listSummary '
                                                                               'usage plan',
                                                               'authority': 'seller',
                                                               'sensitive_response': True,
                                                               'response_mode': 'redacted',
                                                               'notes': 'Retrieve the financial summary for '
                                                                        'the specified time period or '
                                                                        'settlement period.'},
 ('seller_api_finances', 'POST /finances/transfers/2024-06-01/payouts'): {'read_only': False,
                                                                          'rate': 0.017,
                                                                          'burst': 2,
                                                                          'quota_source': 'docs/references/official_models/finances-api-model/transfers_2024-06-01.json#initiatePayout '
                                                                                          'usage plan',
                                                                          'authority': 'seller',
                                                                          'sensitive_response': True,
                                                                          'response_mode': 'redacted',
                                                                          'constraints': ['Require explicit '
                                                                                          'requested action '
                                                                                          'and durable '
                                                                                          'idempotency; '
                                                                                          'never replay an '
                                                                                          'uncertain write.',
                                                                                          'Provider '
                                                                                          'acceptance or a '
                                                                                          'receipt is not '
                                                                                          'proof of '
                                                                                          'completed '
                                                                                          'business effect.',
                                                                                          'Explicitly '
                                                                                          'authorize payout '
                                                                                          'of the '
                                                                                          'provider-determined '
                                                                                          'eligible balance '
                                                                                          'to the default '
                                                                                          'deposit method '
                                                                                          'for the exact '
                                                                                          'marketplace and '
                                                                                          'account type. '
                                                                                          'This API does not '
                                                                                          'accept an amount '
                                                                                          'or currency; do '
                                                                                          'not invent or '
                                                                                          'claim an exact '
                                                                                          'amount.',
                                                                                          'At most one '
                                                                                          'on-demand payout '
                                                                                          'per '
                                                                                          'marketplace/account '
                                                                                          'type in 24 hours; '
                                                                                          'a returned '
                                                                                          'payoutReferenceId '
                                                                                          'is a financial '
                                                                                          'event group ID, '
                                                                                          'not a verified '
                                                                                          'payout '
                                                                                          'completion.'],
                                                                          'money_movement': True,
                                                                          'notes': 'Initiates an on-demand '
                                                                                   "payout to the seller's "
                                                                                   'default deposit method '
                                                                                   'in Seller Central for '
                                                                                   'the given '
                                                                                   '`marketplaceId` and '
                                                                                   '`accountType`, if '
                                                                                   'eligible. You can only '
                                                                                   'initiate one on-demand '
                                                                                   'payout for each '
                                                                                   'marketplace and account '
                                                                                   'type within a 24-hour '
                                                                                   'period.'},
 ('seller_api_finances', 'GET /finances/transfers/2024-06-01/payouts'): {'read_only': True,
                                                                         'rate': 0.5,
                                                                         'burst': 10,
                                                                         'quota_source': 'docs/references/official_models/finances-api-model/transfers_2024-06-01.json#listPayouts '
                                                                                         'usage plan',
                                                                         'authority': 'seller',
                                                                         'sensitive_response': True,
                                                                         'response_mode': 'redacted',
                                                                         'notes': 'Retrieve a list of '
                                                                                  'payouts for the selling '
                                                                                  "partner's account. You "
                                                                                  'can filter results by '
                                                                                  '`marketplaceIds`, '
                                                                                  '`accountType`, date range '
                                                                                  '(`createdAfter` and '
                                                                                  '`createdBefore`), or a '
                                                                                  'specific `payoutId`. By '
                                                                                  'default, the response '
                                                                                  'includes payouts for all '
                                                                                  'available marketplaces '
                                                                                  'and account types. '
                                                                                  'Results are grouped by '
                                                                                  "the seller's account "
                                                                                  'groups. Within each '
                                                                                  'account group results are '
                                                                                  'sorted by their creation '
                                                                                  'date, with the most '
                                                                                  'recent appearing first.'},
 ('seller_api_finances', 'GET /finances/transfers/2024-06-01/paymentMethods'): {'read_only': True,
                                                                                'rate': 0.5,
                                                                                'burst': 30,
                                                                                'quota_source': 'docs/references/official_models/finances-api-model/transfers_2024-06-01.json#getPaymentMethods '
                                                                                                'usage plan',
                                                                                'authority': 'seller',
                                                                                'sensitive_response': True,
                                                                                'response_mode': 'redacted',
                                                                                'notes': 'Returns the list '
                                                                                         'of payment methods '
                                                                                         'for the seller, '
                                                                                         'which can be '
                                                                                         'filtered by method '
                                                                                         'type.'},
 ('seller_api_finances', 'GET /finances/transfers/2024-06-01/payouts/expected'): {'read_only': True,
                                                                                  'rate': 0.5,
                                                                                  'burst': 10,
                                                                                  'quota_source': 'docs/references/official_models/finances-api-model/transfers_2024-06-01.json#listExpectedPayouts '
                                                                                                  'usage '
                                                                                                  'plan',
                                                                                  'authority': 'seller',
                                                                                  'sensitive_response': True,
                                                                                  'response_mode': 'redacted',
                                                                                  'notes': 'Returns the '
                                                                                           'upcoming '
                                                                                           'expected payouts '
                                                                                           'from Amazon '
                                                                                           'associated with '
                                                                                           "a partner's "
                                                                                           'account for the '
                                                                                           'specified '
                                                                                           'parameters.'},
 ('seller_api_invoices', 'GET /tax/invoices/2024-06-19/attributes'): {'read_only': True,
                                                                      'rate': 0.1,
                                                                      'burst': 1,
                                                                      'quota_source': 'docs/references/official_models/invoices-api-model/InvoicesApiModel_2024-06-19.json#getInvoicesAttributes '
                                                                                      'conservative '
                                                                                      'fallback: model has '
                                                                                      'no numeric usage plan',
                                                                      'authority': 'seller',
                                                                      'sensitive_response': True,
                                                                      'response_mode': 'redacted',
                                                                      'notes': 'Returns '
                                                                               'marketplace-dependent '
                                                                               'schemas and their respective '
                                                                               'set of possible values.'},
 ('seller_api_invoices', 'GET /tax/invoices/2024-06-19/documents/{invoicesDocumentId}'): {'read_only': True,
                                                                                          'rate': 0.1,
                                                                                          'burst': 1,
                                                                                          'quota_source': 'docs/references/official_models/invoices-api-model/InvoicesApiModel_2024-06-19.json#getInvoicesDocument '
                                                                                                          'conservative '
                                                                                                          'fallback: '
                                                                                                          'model '
                                                                                                          'has '
                                                                                                          'no '
                                                                                                          'numeric '
                                                                                                          'usage '
                                                                                                          'plan',
                                                                                          'authority': 'seller',
                                                                                          'sensitive_response': True,
                                                                                          'response_mode': 'redacted',
                                                                                          'notes': 'Returns '
                                                                                                   'the '
                                                                                                   'invoice '
                                                                                                   "document's "
                                                                                                   'ID and '
                                                                                                   'URL. Use '
                                                                                                   'the URL '
                                                                                                   'to '
                                                                                                   'download '
                                                                                                   'the ZIP '
                                                                                                   'file, '
                                                                                                   'which '
                                                                                                   'contains '
                                                                                                   'the '
                                                                                                   'invoices '
                                                                                                   'from the '
                                                                                                   'corresponding '
                                                                                                   '`createInvoicesExport` '
                                                                                                   'request.'},
 ('seller_api_invoices', 'POST /tax/invoices/2024-06-19/exports'): {'read_only': False,
                                                                    'rate': 0.1,
                                                                    'burst': 1,
                                                                    'quota_source': 'docs/references/official_models/invoices-api-model/InvoicesApiModel_2024-06-19.json#createInvoicesExport '
                                                                                    'conservative fallback: '
                                                                                    'model has no numeric '
                                                                                    'usage plan',
                                                                    'authority': 'seller',
                                                                    'sensitive_response': True,
                                                                    'response_mode': 'redacted',
                                                                    'constraints': ['Require explicit '
                                                                                    'requested action and '
                                                                                    'durable idempotency; '
                                                                                    'never replay an '
                                                                                    'uncertain write.',
                                                                                    'Provider acceptance or '
                                                                                    'a receipt is not proof '
                                                                                    'of completed business '
                                                                                    'effect.'],
                                                                    'notes': 'Creates an invoice export '
                                                                             'request.',
                                                                    'readback': {'operation_key': 'GET '
                                                                                                  '/tax/invoices/2024-06-19/exports/{exportId}',
                                                                                 'path_bindings': {'exportId': 'response.exportId'},
                                                                                 'query_bindings': {}}},
 ('seller_api_invoices', 'GET /tax/invoices/2024-06-19/exports'): {'read_only': True,
                                                                   'rate': 0.1,
                                                                   'burst': 1,
                                                                   'quota_source': 'docs/references/official_models/invoices-api-model/InvoicesApiModel_2024-06-19.json#getInvoicesExports '
                                                                                   'conservative fallback: '
                                                                                   'model has no numeric '
                                                                                   'usage plan',
                                                                   'authority': 'seller',
                                                                   'sensitive_response': True,
                                                                   'response_mode': 'redacted',
                                                                   'notes': 'Returns invoice exports details '
                                                                            'for exports that match the '
                                                                            'filters that you specify.'},
 ('seller_api_invoices', 'GET /tax/invoices/2024-06-19/exports/{exportId}'): {'read_only': True,
                                                                              'rate': 0.1,
                                                                              'burst': 1,
                                                                              'quota_source': 'docs/references/official_models/invoices-api-model/InvoicesApiModel_2024-06-19.json#getInvoicesExport '
                                                                                              'conservative '
                                                                                              'fallback: '
                                                                                              'model has no '
                                                                                              'numeric usage '
                                                                                              'plan',
                                                                              'authority': 'seller',
                                                                              'sensitive_response': True,
                                                                              'response_mode': 'redacted',
                                                                              'notes': 'Returns invoice '
                                                                                       'export details '
                                                                                       '(including the '
                                                                                       '`exportDocumentId`, '
                                                                                       'if available) for '
                                                                                       'the export that you '
                                                                                       'specify.'},
 ('seller_api_invoices', 'POST /tax/invoices/2024-06-19/governmentInvoiceRequests'): {'read_only': False,
                                                                                      'rate': 0.1,
                                                                                      'burst': 1,
                                                                                      'quota_source': 'docs/references/official_models/invoices-api-model/InvoicesApiModel_2024-06-19.json#createGovernmentInvoice '
                                                                                                      'conservative '
                                                                                                      'fallback: '
                                                                                                      'model '
                                                                                                      'has '
                                                                                                      'no '
                                                                                                      'numeric '
                                                                                                      'usage '
                                                                                                      'plan',
                                                                                      'authority': 'seller',
                                                                                      'sensitive_response': True,
                                                                                      'response_mode': 'redacted',
                                                                                      'constraints': ['Require '
                                                                                                      'explicit '
                                                                                                      'requested '
                                                                                                      'action '
                                                                                                      'and '
                                                                                                      'durable '
                                                                                                      'idempotency; '
                                                                                                      'never '
                                                                                                      'replay '
                                                                                                      'an '
                                                                                                      'uncertain '
                                                                                                      'write.',
                                                                                                      'Provider '
                                                                                                      'acceptance '
                                                                                                      'or a '
                                                                                                      'receipt '
                                                                                                      'is '
                                                                                                      'not '
                                                                                                      'proof '
                                                                                                      'of '
                                                                                                      'completed '
                                                                                                      'business '
                                                                                                      'effect.'],
                                                                                      'notes': 'Submit an '
                                                                                               'asynchronous '
                                                                                               'request to '
                                                                                               'create a '
                                                                                               'government '
                                                                                               'invoice.'},
 ('seller_api_invoices', 'GET /tax/invoices/2024-06-19/governmentInvoiceRequests'): {'read_only': True,
                                                                                     'rate': 0.1,
                                                                                     'burst': 1,
                                                                                     'quota_source': 'docs/references/official_models/invoices-api-model/InvoicesApiModel_2024-06-19.json#getGovernmentInvoiceStatus '
                                                                                                     'conservative '
                                                                                                     'fallback: '
                                                                                                     'model '
                                                                                                     'has no '
                                                                                                     'numeric '
                                                                                                     'usage '
                                                                                                     'plan',
                                                                                     'authority': 'seller',
                                                                                     'sensitive_response': True,
                                                                                     'response_mode': 'redacted',
                                                                                     'notes': 'Retrieve the '
                                                                                              'status of an '
                                                                                              'invoice '
                                                                                              'generation '
                                                                                              'request.'},
 ('seller_api_invoices', 'GET /tax/invoices/2024-06-19/governmentInvoiceRequests/{shipmentId}'): {'read_only': True,
                                                                                                  'rate': 0.1,
                                                                                                  'burst': 1,
                                                                                                  'quota_source': 'docs/references/official_models/invoices-api-model/InvoicesApiModel_2024-06-19.json#getGovernmentInvoiceDocument '
                                                                                                                  'conservative '
                                                                                                                  'fallback: '
                                                                                                                  'model '
                                                                                                                  'has '
                                                                                                                  'no '
                                                                                                                  'numeric '
                                                                                                                  'usage '
                                                                                                                  'plan',
                                                                                                  'authority': 'seller',
                                                                                                  'sensitive_response': True,
                                                                                                  'response_mode': 'redacted',
                                                                                                  'notes': 'Retrieve '
                                                                                                           'the '
                                                                                                           'URL '
                                                                                                           'of '
                                                                                                           'an '
                                                                                                           'invoice '
                                                                                                           'document.'},
 ('seller_api_invoices', 'GET /tax/invoices/2024-06-19/invoices'): {'read_only': True,
                                                                    'rate': 0.1,
                                                                    'burst': 1,
                                                                    'quota_source': 'docs/references/official_models/invoices-api-model/InvoicesApiModel_2024-06-19.json#getInvoices '
                                                                                    'conservative fallback: '
                                                                                    'model has no numeric '
                                                                                    'usage plan',
                                                                    'authority': 'seller',
                                                                    'sensitive_response': True,
                                                                    'response_mode': 'redacted',
                                                                    'notes': 'Returns invoice details for '
                                                                             'the invoices that match the '
                                                                             'filters that you specify.'},
 ('seller_api_invoices', 'GET /tax/invoices/2024-06-19/invoices/{invoiceId}'): {'read_only': True,
                                                                                'rate': 0.1,
                                                                                'burst': 1,
                                                                                'quota_source': 'docs/references/official_models/invoices-api-model/InvoicesApiModel_2024-06-19.json#getInvoice '
                                                                                                'conservative '
                                                                                                'fallback: '
                                                                                                'model has '
                                                                                                'no numeric '
                                                                                                'usage plan',
                                                                                'authority': 'seller',
                                                                                'sensitive_response': True,
                                                                                'response_mode': 'redacted',
                                                                                'notes': 'Returns invoice '
                                                                                         'data for the '
                                                                                         'specified invoice. '
                                                                                         'This operation '
                                                                                         'returns only a '
                                                                                         'subset of the '
                                                                                         'invoices data; '
                                                                                         'refer to the '
                                                                                         'response '
                                                                                         'definition to get '
                                                                                         'all the possible '
                                                                                         'attributes.'},
 ('seller_api_messaging', 'GET /messaging/v1/orders/{amazonOrderId}'): {'read_only': True,
                                                                        'rate': 1.0,
                                                                        'burst': 5,
                                                                        'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#getMessagingActionsForOrder '
                                                                                        'usage plan',
                                                                        'authority': 'seller',
                                                                        'sensitive_response': True,
                                                                        'response_mode': 'redacted',
                                                                        'notes': 'Returns a list of message '
                                                                                 'types that are available '
                                                                                 'for an order that you '
                                                                                 'specify. A message type is '
                                                                                 'represented by an actions '
                                                                                 'object, which contains a '
                                                                                 'path and query '
                                                                                 'parameter(s). You can use '
                                                                                 'the path and parameter(s) '
                                                                                 'to call an operation that '
                                                                                 'sends a message.'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/confirmCustomizationDetails'): {'read_only': False,
                                                                                                              'rate': 1.0,
                                                                                                              'burst': 5,
                                                                                                              'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#confirmCustomizationDetails '
                                                                                                                              'usage '
                                                                                                                              'plan',
                                                                                                              'authority': 'seller',
                                                                                                              'sensitive_response': True,
                                                                                                              'response_mode': 'redacted',
                                                                                                              'constraints': ['Require '
                                                                                                                              'explicit '
                                                                                                                              'requested '
                                                                                                                              'action '
                                                                                                                              'and '
                                                                                                                              'durable '
                                                                                                                              'idempotency; '
                                                                                                                              'never '
                                                                                                                              'replay '
                                                                                                                              'an '
                                                                                                                              'uncertain '
                                                                                                                              'write.',
                                                                                                                              'Provider '
                                                                                                                              'acceptance '
                                                                                                                              'or '
                                                                                                                              'a '
                                                                                                                              'receipt '
                                                                                                                              'is '
                                                                                                                              'not '
                                                                                                                              'proof '
                                                                                                                              'of '
                                                                                                                              'completed '
                                                                                                                              'business '
                                                                                                                              'effect.'],
                                                                                                              'communication': True,
                                                                                                              'notes': 'Sends '
                                                                                                                       'a '
                                                                                                                       'message '
                                                                                                                       'asking '
                                                                                                                       'a '
                                                                                                                       'buyer '
                                                                                                                       'to '
                                                                                                                       'provide '
                                                                                                                       'or '
                                                                                                                       'verify '
                                                                                                                       'customization '
                                                                                                                       'details '
                                                                                                                       'such '
                                                                                                                       'as '
                                                                                                                       'name '
                                                                                                                       'spelling, '
                                                                                                                       'images, '
                                                                                                                       'initials, '
                                                                                                                       'etc.'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/confirmDeliveryDetails'): {'read_only': False,
                                                                                                         'rate': 1.0,
                                                                                                         'burst': 5,
                                                                                                         'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#createConfirmDeliveryDetails '
                                                                                                                         'usage '
                                                                                                                         'plan',
                                                                                                         'authority': 'seller',
                                                                                                         'sensitive_response': True,
                                                                                                         'response_mode': 'redacted',
                                                                                                         'constraints': ['Require '
                                                                                                                         'explicit '
                                                                                                                         'requested '
                                                                                                                         'action '
                                                                                                                         'and '
                                                                                                                         'durable '
                                                                                                                         'idempotency; '
                                                                                                                         'never '
                                                                                                                         'replay '
                                                                                                                         'an '
                                                                                                                         'uncertain '
                                                                                                                         'write.',
                                                                                                                         'Provider '
                                                                                                                         'acceptance '
                                                                                                                         'or '
                                                                                                                         'a '
                                                                                                                         'receipt '
                                                                                                                         'is '
                                                                                                                         'not '
                                                                                                                         'proof '
                                                                                                                         'of '
                                                                                                                         'completed '
                                                                                                                         'business '
                                                                                                                         'effect.'],
                                                                                                         'communication': True,
                                                                                                         'notes': 'Sends '
                                                                                                                  'a '
                                                                                                                  'message '
                                                                                                                  'to '
                                                                                                                  'a '
                                                                                                                  'buyer '
                                                                                                                  'to '
                                                                                                                  'arrange '
                                                                                                                  'a '
                                                                                                                  'delivery '
                                                                                                                  'or '
                                                                                                                  'to '
                                                                                                                  'confirm '
                                                                                                                  'contact '
                                                                                                                  'information '
                                                                                                                  'for '
                                                                                                                  'making '
                                                                                                                  'a '
                                                                                                                  'delivery.'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/legalDisclosure'): {'read_only': False,
                                                                                                  'rate': 1.0,
                                                                                                  'burst': 5,
                                                                                                  'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#createLegalDisclosure '
                                                                                                                  'usage '
                                                                                                                  'plan',
                                                                                                  'authority': 'seller',
                                                                                                  'sensitive_response': True,
                                                                                                  'response_mode': 'redacted',
                                                                                                  'constraints': ['Require '
                                                                                                                  'explicit '
                                                                                                                  'requested '
                                                                                                                  'action '
                                                                                                                  'and '
                                                                                                                  'durable '
                                                                                                                  'idempotency; '
                                                                                                                  'never '
                                                                                                                  'replay '
                                                                                                                  'an '
                                                                                                                  'uncertain '
                                                                                                                  'write.',
                                                                                                                  'Provider '
                                                                                                                  'acceptance '
                                                                                                                  'or '
                                                                                                                  'a '
                                                                                                                  'receipt '
                                                                                                                  'is '
                                                                                                                  'not '
                                                                                                                  'proof '
                                                                                                                  'of '
                                                                                                                  'completed '
                                                                                                                  'business '
                                                                                                                  'effect.'],
                                                                                                  'communication': True,
                                                                                                  'notes': 'Sends '
                                                                                                           'a '
                                                                                                           'critical '
                                                                                                           'message '
                                                                                                           'that '
                                                                                                           'contains '
                                                                                                           'documents '
                                                                                                           'that '
                                                                                                           'a '
                                                                                                           'seller '
                                                                                                           'is '
                                                                                                           'legally '
                                                                                                           'obligated '
                                                                                                           'to '
                                                                                                           'provide '
                                                                                                           'to '
                                                                                                           'the '
                                                                                                           'buyer. '
                                                                                                           'This '
                                                                                                           'message '
                                                                                                           'should '
                                                                                                           'only '
                                                                                                           'be '
                                                                                                           'used '
                                                                                                           'to '
                                                                                                           'deliver '
                                                                                                           'documents '
                                                                                                           'that '
                                                                                                           'are '
                                                                                                           'required '
                                                                                                           'by '
                                                                                                           'law.'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/confirmOrderDetails'): {'read_only': False,
                                                                                                      'rate': 1.0,
                                                                                                      'burst': 5,
                                                                                                      'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#createConfirmOrderDetails '
                                                                                                                      'usage '
                                                                                                                      'plan',
                                                                                                      'authority': 'seller',
                                                                                                      'sensitive_response': True,
                                                                                                      'response_mode': 'redacted',
                                                                                                      'constraints': ['Require '
                                                                                                                      'explicit '
                                                                                                                      'requested '
                                                                                                                      'action '
                                                                                                                      'and '
                                                                                                                      'durable '
                                                                                                                      'idempotency; '
                                                                                                                      'never '
                                                                                                                      'replay '
                                                                                                                      'an '
                                                                                                                      'uncertain '
                                                                                                                      'write.',
                                                                                                                      'Provider '
                                                                                                                      'acceptance '
                                                                                                                      'or '
                                                                                                                      'a '
                                                                                                                      'receipt '
                                                                                                                      'is '
                                                                                                                      'not '
                                                                                                                      'proof '
                                                                                                                      'of '
                                                                                                                      'completed '
                                                                                                                      'business '
                                                                                                                      'effect.'],
                                                                                                      'communication': True,
                                                                                                      'notes': 'Sends '
                                                                                                               'a '
                                                                                                               'message '
                                                                                                               'to '
                                                                                                               'ask '
                                                                                                               'a '
                                                                                                               'buyer '
                                                                                                               'an '
                                                                                                               'order-related '
                                                                                                               'question '
                                                                                                               'prior '
                                                                                                               'to '
                                                                                                               'shipping '
                                                                                                               'their '
                                                                                                               'order.'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/confirmServiceDetails'): {'read_only': False,
                                                                                                        'rate': 1.0,
                                                                                                        'burst': 5,
                                                                                                        'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#createConfirmServiceDetails '
                                                                                                                        'usage '
                                                                                                                        'plan',
                                                                                                        'authority': 'seller',
                                                                                                        'sensitive_response': True,
                                                                                                        'response_mode': 'redacted',
                                                                                                        'constraints': ['Require '
                                                                                                                        'explicit '
                                                                                                                        'requested '
                                                                                                                        'action '
                                                                                                                        'and '
                                                                                                                        'durable '
                                                                                                                        'idempotency; '
                                                                                                                        'never '
                                                                                                                        'replay '
                                                                                                                        'an '
                                                                                                                        'uncertain '
                                                                                                                        'write.',
                                                                                                                        'Provider '
                                                                                                                        'acceptance '
                                                                                                                        'or '
                                                                                                                        'a '
                                                                                                                        'receipt '
                                                                                                                        'is '
                                                                                                                        'not '
                                                                                                                        'proof '
                                                                                                                        'of '
                                                                                                                        'completed '
                                                                                                                        'business '
                                                                                                                        'effect.'],
                                                                                                        'communication': True,
                                                                                                        'notes': 'Sends '
                                                                                                                 'a '
                                                                                                                 'message '
                                                                                                                 'to '
                                                                                                                 'contact '
                                                                                                                 'a '
                                                                                                                 'Home '
                                                                                                                 'Service '
                                                                                                                 'customer '
                                                                                                                 'to '
                                                                                                                 'arrange '
                                                                                                                 'a '
                                                                                                                 'service '
                                                                                                                 'call '
                                                                                                                 'or '
                                                                                                                 'to '
                                                                                                                 'gather '
                                                                                                                 'information '
                                                                                                                 'prior '
                                                                                                                 'to '
                                                                                                                 'a '
                                                                                                                 'service '
                                                                                                                 'call.'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/warranty'): {'read_only': False,
                                                                                           'rate': 1.0,
                                                                                           'burst': 5,
                                                                                           'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#CreateWarranty '
                                                                                                           'usage '
                                                                                                           'plan',
                                                                                           'authority': 'seller',
                                                                                           'sensitive_response': True,
                                                                                           'response_mode': 'redacted',
                                                                                           'constraints': ['Require '
                                                                                                           'explicit '
                                                                                                           'requested '
                                                                                                           'action '
                                                                                                           'and '
                                                                                                           'durable '
                                                                                                           'idempotency; '
                                                                                                           'never '
                                                                                                           'replay '
                                                                                                           'an '
                                                                                                           'uncertain '
                                                                                                           'write.',
                                                                                                           'Provider '
                                                                                                           'acceptance '
                                                                                                           'or '
                                                                                                           'a '
                                                                                                           'receipt '
                                                                                                           'is '
                                                                                                           'not '
                                                                                                           'proof '
                                                                                                           'of '
                                                                                                           'completed '
                                                                                                           'business '
                                                                                                           'effect.'],
                                                                                           'communication': True,
                                                                                           'notes': 'Sends a '
                                                                                                    'message '
                                                                                                    'to a '
                                                                                                    'buyer '
                                                                                                    'to '
                                                                                                    'provide '
                                                                                                    'details '
                                                                                                    'about '
                                                                                                    'warranty '
                                                                                                    'information '
                                                                                                    'on a '
                                                                                                    'purchase '
                                                                                                    'in '
                                                                                                    'their '
                                                                                                    'order.'},
 ('seller_api_messaging', 'GET /messaging/v1/orders/{amazonOrderId}/attributes'): {'read_only': True,
                                                                                   'rate': 1.0,
                                                                                   'burst': 5,
                                                                                   'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#GetAttributes '
                                                                                                   'usage '
                                                                                                   'plan',
                                                                                   'authority': 'seller',
                                                                                   'sensitive_response': True,
                                                                                   'response_mode': 'redacted',
                                                                                   'notes': 'Returns a '
                                                                                            'response '
                                                                                            'containing '
                                                                                            'attributes '
                                                                                            'related to an '
                                                                                            'order. This '
                                                                                            'includes buyer '
                                                                                            'preferences.'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/digitalAccessKey'): {'read_only': False,
                                                                                                   'rate': 1.0,
                                                                                                   'burst': 5,
                                                                                                   'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#createDigitalAccessKey '
                                                                                                                   'usage '
                                                                                                                   'plan',
                                                                                                   'authority': 'seller',
                                                                                                   'sensitive_response': True,
                                                                                                   'response_mode': 'redacted',
                                                                                                   'constraints': ['Require '
                                                                                                                   'explicit '
                                                                                                                   'requested '
                                                                                                                   'action '
                                                                                                                   'and '
                                                                                                                   'durable '
                                                                                                                   'idempotency; '
                                                                                                                   'never '
                                                                                                                   'replay '
                                                                                                                   'an '
                                                                                                                   'uncertain '
                                                                                                                   'write.',
                                                                                                                   'Provider '
                                                                                                                   'acceptance '
                                                                                                                   'or '
                                                                                                                   'a '
                                                                                                                   'receipt '
                                                                                                                   'is '
                                                                                                                   'not '
                                                                                                                   'proof '
                                                                                                                   'of '
                                                                                                                   'completed '
                                                                                                                   'business '
                                                                                                                   'effect.'],
                                                                                                   'communication': True,
                                                                                                   'notes': 'Sends '
                                                                                                            'a '
                                                                                                            'buyer '
                                                                                                            'a '
                                                                                                            'message '
                                                                                                            'to '
                                                                                                            'share '
                                                                                                            'a '
                                                                                                            'digital '
                                                                                                            'access '
                                                                                                            'key '
                                                                                                            'that '
                                                                                                            'is '
                                                                                                            'required '
                                                                                                            'to '
                                                                                                            'utilize '
                                                                                                            'digital '
                                                                                                            'content '
                                                                                                            'in '
                                                                                                            'their '
                                                                                                            'order.'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/unexpectedProblem'): {'read_only': False,
                                                                                                    'rate': 1.0,
                                                                                                    'burst': 5,
                                                                                                    'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#createUnexpectedProblem '
                                                                                                                    'usage '
                                                                                                                    'plan',
                                                                                                    'authority': 'seller',
                                                                                                    'sensitive_response': True,
                                                                                                    'response_mode': 'redacted',
                                                                                                    'constraints': ['Require '
                                                                                                                    'explicit '
                                                                                                                    'requested '
                                                                                                                    'action '
                                                                                                                    'and '
                                                                                                                    'durable '
                                                                                                                    'idempotency; '
                                                                                                                    'never '
                                                                                                                    'replay '
                                                                                                                    'an '
                                                                                                                    'uncertain '
                                                                                                                    'write.',
                                                                                                                    'Provider '
                                                                                                                    'acceptance '
                                                                                                                    'or '
                                                                                                                    'a '
                                                                                                                    'receipt '
                                                                                                                    'is '
                                                                                                                    'not '
                                                                                                                    'proof '
                                                                                                                    'of '
                                                                                                                    'completed '
                                                                                                                    'business '
                                                                                                                    'effect.'],
                                                                                                    'communication': True,
                                                                                                    'notes': 'Sends '
                                                                                                             'a '
                                                                                                             'critical '
                                                                                                             'message '
                                                                                                             'to '
                                                                                                             'a '
                                                                                                             'buyer '
                                                                                                             'that '
                                                                                                             'an '
                                                                                                             'unexpected '
                                                                                                             'problem '
                                                                                                             'was '
                                                                                                             'encountered '
                                                                                                             'affecting '
                                                                                                             'the '
                                                                                                             'completion '
                                                                                                             'of '
                                                                                                             'the '
                                                                                                             'order.'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/invoice'): {'read_only': False,
                                                                                          'rate': 0.1,
                                                                                          'burst': 1,
                                                                                          'quota_source': 'docs/references/official_models/messaging-api-model/messaging.json#sendInvoice '
                                                                                                          'conservative '
                                                                                                          'fallback: '
                                                                                                          'model '
                                                                                                          'has '
                                                                                                          'no '
                                                                                                          'numeric '
                                                                                                          'usage '
                                                                                                          'plan',
                                                                                          'authority': 'seller',
                                                                                          'sensitive_response': True,
                                                                                          'response_mode': 'redacted',
                                                                                          'constraints': ['Require '
                                                                                                          'explicit '
                                                                                                          'requested '
                                                                                                          'action '
                                                                                                          'and '
                                                                                                          'durable '
                                                                                                          'idempotency; '
                                                                                                          'never '
                                                                                                          'replay '
                                                                                                          'an '
                                                                                                          'uncertain '
                                                                                                          'write.',
                                                                                                          'Provider '
                                                                                                          'acceptance '
                                                                                                          'or '
                                                                                                          'a '
                                                                                                          'receipt '
                                                                                                          'is '
                                                                                                          'not '
                                                                                                          'proof '
                                                                                                          'of '
                                                                                                          'completed '
                                                                                                          'business '
                                                                                                          'effect.'],
                                                                                          'communication': True,
                                                                                          'notes': 'Sends a '
                                                                                                   'message '
                                                                                                   'providing '
                                                                                                   'the '
                                                                                                   'buyer an '
                                                                                                   'invoice'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/amazonMotors'): {'read_only': False,
                                                                                              'rate': 1.0,
                                                                                              'burst': 5,
                                                                                              'quota_source': 'docs/references/official_models/messaging-api-model/messaging_mirror_v1_fragment.json#createAmazonMotors '
                                                                                                                              'usage plan (mirror-sourced, NOT official)',
                                                                                              'authority': 'seller',
                                                                                              'sensitive_response': True,
                                                                                              'response_mode': 'redacted',
                                                                                              'constraints': ['Require '
                                                                                                                              'explicit '
                                                                                                                              'requested '
                                                                                                                              'action '
                                                                                                                              'and '
                                                                                                                              'durable '
                                                                                                                              'idempotency; '
                                                                                                                              'never '
                                                                                                                              'replay '
                                                                                                                              'an '
                                                                                                                              'uncertain '
                                                                                                                              'write.',
                                                                                                                              'Provider '
                                                                                                                              'acceptance '
                                                                                                                              'or '
                                                                                                                              'a '
                                                                                                                              'receipt '
                                                                                                                              'is '
                                                                                                                              'not '
                                                                                                                              'proof '
                                                                                                                              'of '
                                                                                                                              'completed '
                                                                                                                              'business '
                                                                                                                              'effect.',
                                                                                                                              'Live '
                                                                                                                              'use '
                                                                                                                              'needs '
                                                                                                                              'the '
                                                                                                                              'Buyer '
                                                                                                                              'Communication '
                                                                                                                              'role '
                                                                                                                              'and '
                                                                                                                              'a '
                                                                                                                              'real '
                                                                                                                              'buyer '
                                                                                                                              'case; '
                                                                                                                              'never '
                                                                                                                              'probe-send.'],
                                                                                              'communication': True,
                                                                                              'notes': 'MIRROR-SOURCED (absent from the current official v1 model): sends an Amazon Motors message to a buyer, optionally with attachments. Path and attachments body shape from SDKs generated from an earlier v1 revision. Live call is the arbiter; a 404/400 means the operation does not exist in the current API.'},
 ('seller_api_messaging', 'POST /messaging/v1/orders/{amazonOrderId}/messages/negativeFeedbackRemoval'): {'read_only': False,
                                                                                                          'rate': 1.0,
                                                                                                          'burst': 5,
                                                                                                          'quota_source': 'docs/references/official_models/messaging-api-model/messaging_mirror_v1_fragment.json#createNegativeFeedbackRemoval '
                                                                                                                                          'usage plan (mirror-sourced, NOT official)',
                                                                                                          'authority': 'seller',
                                                                                                          'sensitive_response': True,
                                                                                                          'response_mode': 'redacted',
                                                                                                          'constraints': ['Require '
                                                                                                                                          'explicit '
                                                                                                                                          'requested '
                                                                                                                                          'action '
                                                                                                                                          'and '
                                                                                                                                          'durable '
                                                                                                                                          'idempotency; '
                                                                                                                                          'never '
                                                                                                                                          'replay '
                                                                                                                                          'an '
                                                                                                                                          'uncertain '
                                                                                                                                          'write.',
                                                                                                                                          'Provider '
                                                                                                                                          'acceptance '
                                                                                                                                          'or '
                                                                                                                                          'a '
                                                                                                                                          'receipt '
                                                                                                                                          'is '
                                                                                                                                          'not '
                                                                                                                                          'proof '
                                                                                                                                          'of '
                                                                                                                                          'completed '
                                                                                                                                          'business '
                                                                                                                                          'effect.',
                                                                                                                                          'Live '
                                                                                                                                          'use '
                                                                                                                                          'needs '
                                                                                                                                          'the '
                                                                                                                                          'Buyer '
                                                                                                                                          'Communication '
                                                                                                                                          'role '
                                                                                                                                          'and '
                                                                                                                                          'a '
                                                                                                                                          'real '
                                                                                                                                          'buyer '
                                                                                                                                          'case; '
                                                                                                                                          'never '
                                                                                                                                          'probe-send.'],
                                                                                                          'communication': True,
                                                                                                          'notes': 'MIRROR-SOURCED (absent from the current official v1 model): sends a message to a buyer requesting removal of negative feedback. Path and bodyless shape from SDKs generated from an earlier v1 revision. Live call is the arbiter; a 404/400 means the operation does not exist in the current API.'},
 ('seller_api_notifications', 'GET /notifications/v1/subscriptions'): {'read_only': True,
                                                                       'rate': 1.0,
                                                                       'burst': 5,
                                                                       'quota_source': 'docs/references/official_models/notifications-api-model/notifications.json#getSubscriptions '
                                                                                       'usage plan',
                                                                       'authority': 'seller',
                                                                       'sensitive_response': True,
                                                                       'response_mode': 'redacted',
                                                                       'notes': 'Returns information about '
                                                                                'subscriptions of the '
                                                                                'specified notification '
                                                                                'type. You can use this API '
                                                                                'to retrieve all '
                                                                                'subscriptions when multiple '
                                                                                'subscriptions exist for a '
                                                                                'notification type (for '
                                                                                'example, when using filter '
                                                                                'expressions).'},
 ('seller_api_notifications', 'GET /notifications/v1/subscriptions/{notificationType}'): {'read_only': True,
                                                                                          'rate': 1.0,
                                                                                          'burst': 5,
                                                                                          'quota_source': 'docs/references/official_models/notifications-api-model/notifications.json#getSubscription '
                                                                                                          'usage '
                                                                                                          'plan',
                                                                                          'authority': 'seller',
                                                                                          'sensitive_response': True,
                                                                                          'response_mode': 'redacted',
                                                                                          'notes': 'Returns '
                                                                                                   'information '
                                                                                                   'about '
                                                                                                   'subscription '
                                                                                                   'of the '
                                                                                                   'specified '
                                                                                                   'notification '
                                                                                                   'type and '
                                                                                                   'payload '
                                                                                                   'version. '
                                                                                                   '`payloadVersion` '
                                                                                                   'is an '
                                                                                                   'optional '
                                                                                                   'parameter. '
                                                                                                   'When you '
                                                                                                   'do not '
                                                                                                   'provide '
                                                                                                   '`payloadVersion`, '
                                                                                                   'the '
                                                                                                   'operation '
                                                                                                   'returns '
                                                                                                   'the '
                                                                                                   'latest '
                                                                                                   'payload '
                                                                                                   'version '
                                                                                                   "subscription's "
                                                                                                   'information. '
                                                                                                   'You can '
                                                                                                   'use this '
                                                                                                   'API to '
                                                                                                   'get '
                                                                                                   'subscription '
                                                                                                   'information '
                                                                                                   'when you '
                                                                                                   'do not '
                                                                                                   'have a '
                                                                                                   'subscription '
                                                                                                   'identifier.'},
 ('seller_api_notifications', 'POST /notifications/v1/subscriptions/{notificationType}'): {'read_only': False,
                                                                                           'rate': 1.0,
                                                                                           'burst': 5,
                                                                                           'quota_source': 'docs/references/official_models/notifications-api-model/notifications.json#createSubscription '
                                                                                                           'usage '
                                                                                                           'plan',
                                                                                           'authority': 'seller',
                                                                                           'sensitive_response': True,
                                                                                           'response_mode': 'redacted',
                                                                                           'constraints': ['Require '
                                                                                                           'explicit '
                                                                                                           'requested '
                                                                                                           'action '
                                                                                                           'and '
                                                                                                           'durable '
                                                                                                           'idempotency; '
                                                                                                           'never '
                                                                                                           'replay '
                                                                                                           'an '
                                                                                                           'uncertain '
                                                                                                           'write.',
                                                                                                           'Provider '
                                                                                                           'acceptance '
                                                                                                           'or '
                                                                                                           'a '
                                                                                                           'receipt '
                                                                                                           'is '
                                                                                                           'not '
                                                                                                           'proof '
                                                                                                           'of '
                                                                                                           'completed '
                                                                                                           'business '
                                                                                                           'effect.'],
                                                                                           'notes': 'Creates '
                                                                                                    'a '
                                                                                                    'subscription '
                                                                                                    'for the '
                                                                                                    'specified '
                                                                                                    'notification '
                                                                                                    'type to '
                                                                                                    'be '
                                                                                                    'delivered '
                                                                                                    'to the '
                                                                                                    'specified '
                                                                                                    'destination. '
                                                                                                    'Before '
                                                                                                    'you can '
                                                                                                    'subscribe, '
                                                                                                    'you '
                                                                                                    'must '
                                                                                                    'first '
                                                                                                    'create '
                                                                                                    'the '
                                                                                                    'destination '
                                                                                                    'by '
                                                                                                    'calling '
                                                                                                    'the '
                                                                                                    '`createDestination` '
                                                                                                    'operation. '
                                                                                                    'If the '
                                                                                                    'notification '
                                                                                                    'type '
                                                                                                    'that '
                                                                                                    'you '
                                                                                                    'specify '
                                                                                                    'supports '
                                                                                                    'multiple '
                                                                                                    'payload '
                                                                                                    'versions, '
                                                                                                    'you can '
                                                                                                    'use '
                                                                                                    'this '
                                                                                                    'operation '
                                                                                                    'to '
                                                                                                    'subscribe '
                                                                                                    'to a '
                                                                                                    'different '
                                                                                                    'payload '
                                                                                                    'version '
                                                                                                    'if you '
                                                                                                    'already '
                                                                                                    'have an '
                                                                                                    'existing '
                                                                                                    'subscription '
                                                                                                    'for a '
                                                                                                    'different '
                                                                                                    'payload '
                                                                                                    'version.',
                                                                                           'readback': {'operation_key': 'GET '
                                                                                                                         '/notifications/v1/subscriptions/{notificationType}',
                                                                                                        'path_bindings': {'notificationType': 'path.notificationType'},
                                                                                                        'query_bindings': {'payloadVersion': 'body.payloadVersion'}}},
 ('seller_api_notifications', 'GET /notifications/v1/subscriptions/{notificationType}/{subscriptionId}'): {'read_only': True,
                                                                                                           'rate': 1.0,
                                                                                                           'burst': 5,
                                                                                                           'quota_source': 'docs/references/official_models/notifications-api-model/notifications.json#getSubscriptionById '
                                                                                                                           'usage '
                                                                                                                           'plan',
                                                                                                           'authority': 'operator',
                                                                                                           'sensitive_response': True,
                                                                                                           'response_mode': 'redacted',
                                                                                                           'grantless': True,
                                                                                                           'notes': 'Returns '
                                                                                                                    'information '
                                                                                                                    'about '
                                                                                                                    'a '
                                                                                                                    'subscription '
                                                                                                                    'for '
                                                                                                                    'the '
                                                                                                                    'specified '
                                                                                                                    'notification '
                                                                                                                    'type. '
                                                                                                                    'The '
                                                                                                                    '`getSubscriptionById` '
                                                                                                                    'operation '
                                                                                                                    'is '
                                                                                                                    'grantless. '
                                                                                                                    'For '
                                                                                                                    'more '
                                                                                                                    'information, '
                                                                                                                    'refer '
                                                                                                                    'to '
                                                                                                                    '[Grantless '
                                                                                                                    'Operations](https://developer-docs.amazon.com/sp-api/docs/grantless-operations) '
                                                                                                                    'in '
                                                                                                                    'the '
                                                                                                                    'Selling '
                                                                                                                    'Partner '
                                                                                                                    'API '
                                                                                                                    'Developer '
                                                                                                                    'Guide.',
                                                                                                           'grantless_scope': 'sellingpartnerapi::notifications',
                                                                                                           'grantless_scope_source': 'https://developer-docs.amazon.com/sp-api/docs/connecting-to-the-selling-partner-api '
                                                                                                                                     '(verified '
                                                                                                                                     '2026-10-28)'},
 ('seller_api_notifications', 'DELETE /notifications/v1/subscriptions/{notificationType}/{subscriptionId}'): {'read_only': False,
                                                                                                              'rate': 1.0,
                                                                                                              'burst': 5,
                                                                                                              'quota_source': 'docs/references/official_models/notifications-api-model/notifications.json#deleteSubscriptionById '
                                                                                                                              'usage '
                                                                                                                              'plan',
                                                                                                              'authority': 'operator',
                                                                                                              'sensitive_response': True,
                                                                                                              'response_mode': 'redacted',
                                                                                                              'grantless': True,
                                                                                                              'constraints': ['Require '
                                                                                                                              'explicit '
                                                                                                                              'requested '
                                                                                                                              'action '
                                                                                                                              'and '
                                                                                                                              'durable '
                                                                                                                              'idempotency; '
                                                                                                                              'never '
                                                                                                                              'replay '
                                                                                                                              'an '
                                                                                                                              'uncertain '
                                                                                                                              'write.',
                                                                                                                              'Provider '
                                                                                                                              'acceptance '
                                                                                                                              'or '
                                                                                                                              'a '
                                                                                                                              'receipt '
                                                                                                                              'is '
                                                                                                                              'not '
                                                                                                                              'proof '
                                                                                                                              'of '
                                                                                                                              'completed '
                                                                                                                              'business '
                                                                                                                              'effect.'],
                                                                                                              'notes': 'Deletes '
                                                                                                                       'the '
                                                                                                                       'subscription '
                                                                                                                       'indicated '
                                                                                                                       'by '
                                                                                                                       'the '
                                                                                                                       'subscription '
                                                                                                                       'identifier '
                                                                                                                       'and '
                                                                                                                       'notification '
                                                                                                                       'type '
                                                                                                                       'that '
                                                                                                                       'you '
                                                                                                                       'specify. '
                                                                                                                       'The '
                                                                                                                       'subscription '
                                                                                                                       'identifier '
                                                                                                                       'can '
                                                                                                                       'be '
                                                                                                                       'for '
                                                                                                                       'any '
                                                                                                                       'subscription '
                                                                                                                       'associated '
                                                                                                                       'with '
                                                                                                                       'your '
                                                                                                                       'application. '
                                                                                                                       'After '
                                                                                                                       'you '
                                                                                                                       'successfully '
                                                                                                                       'call '
                                                                                                                       'this '
                                                                                                                       'operation, '
                                                                                                                       'notifications '
                                                                                                                       'will '
                                                                                                                       'stop '
                                                                                                                       'being '
                                                                                                                       'sent '
                                                                                                                       'for '
                                                                                                                       'the '
                                                                                                                       'associated '
                                                                                                                       'subscription. '
                                                                                                                       'The '
                                                                                                                       '`deleteSubscriptionById` '
                                                                                                                       'operation '
                                                                                                                       'is '
                                                                                                                       'grantless. '
                                                                                                                       'For '
                                                                                                                       'more '
                                                                                                                       'information, '
                                                                                                                       'refer '
                                                                                                                       'to '
                                                                                                                       '[Grantless '
                                                                                                                       'Operations](https://developer-docs.amazon.com/sp-api/docs/grantless-operations) '
                                                                                                                       'in '
                                                                                                                       'the '
                                                                                                                       'Selling '
                                                                                                                       'Partner '
                                                                                                                       'API '
                                                                                                                       'Developer '
                                                                                                                       'Guide.',
                                                                                                              'readback': {'operation_key': 'GET '
                                                                                                                                            '/notifications/v1/subscriptions/{notificationType}/{subscriptionId}',
                                                                                                                           'path_bindings': {'notificationType': 'path.notificationType',
                                                                                                                                             'subscriptionId': 'path.subscriptionId'},
                                                                                                                           'query_bindings': {}},
                                                                                                              'grantless_scope': 'sellingpartnerapi::notifications',
                                                                                                              'grantless_scope_source': 'https://developer-docs.amazon.com/sp-api/docs/connecting-to-the-selling-partner-api '
                                                                                                                                        '(verified '
                                                                                                                                        '2026-10-28)'},
 ('seller_api_notifications', 'GET /notifications/v1/destinations'): {'read_only': True,
                                                                      'rate': 1.0,
                                                                      'burst': 5,
                                                                      'quota_source': 'docs/references/official_models/notifications-api-model/notifications.json#getDestinations '
                                                                                      'usage plan',
                                                                      'authority': 'operator',
                                                                      'sensitive_response': True,
                                                                      'response_mode': 'redacted',
                                                                      'grantless': True,
                                                                      'notes': 'Returns information about '
                                                                               'all destinations. The '
                                                                               '`getDestinations` operation '
                                                                               'is grantless. For more '
                                                                               'information, refer to '
                                                                               '[Grantless '
                                                                               'Operations](https://developer-docs.amazon.com/sp-api/docs/grantless-operations) '
                                                                               'in the Selling Partner API '
                                                                               'Developer Guide.',
                                                                      'grantless_scope': 'sellingpartnerapi::notifications',
                                                                      'grantless_scope_source': 'https://developer-docs.amazon.com/sp-api/docs/connecting-to-the-selling-partner-api '
                                                                                                '(verified '
                                                                                                '2026-10-28)'},
 ('seller_api_notifications', 'POST /notifications/v1/destinations'): {'read_only': False,
                                                                       'rate': 1.0,
                                                                       'burst': 5,
                                                                       'quota_source': 'docs/references/official_models/notifications-api-model/notifications.json#createDestination '
                                                                                       'usage plan',
                                                                       'authority': 'operator',
                                                                       'sensitive_response': True,
                                                                       'response_mode': 'redacted',
                                                                       'grantless': True,
                                                                       'constraints': ['Require explicit '
                                                                                       'requested action and '
                                                                                       'durable idempotency; '
                                                                                       'never replay an '
                                                                                       'uncertain write.',
                                                                                       'Provider acceptance '
                                                                                       'or a receipt is not '
                                                                                       'proof of completed '
                                                                                       'business effect.'],
                                                                       'notes': 'Creates a destination '
                                                                                'resource to receive '
                                                                                'notifications. The '
                                                                                '`createDestination` '
                                                                                'operation is grantless. For '
                                                                                'more information, refer to '
                                                                                '[Grantless '
                                                                                'Operations](https://developer-docs.amazon.com/sp-api/docs/grantless-operations) '
                                                                                'in the Selling Partner API '
                                                                                'Developer Guide.',
                                                                       'readback': {'operation_key': 'GET '
                                                                                                     '/notifications/v1/destinations/{destinationId}',
                                                                                    'path_bindings': {'destinationId': 'response.payload.destinationId'},
                                                                                    'query_bindings': {}},
                                                                       'grantless_scope': 'sellingpartnerapi::notifications',
                                                                       'grantless_scope_source': 'https://developer-docs.amazon.com/sp-api/docs/connecting-to-the-selling-partner-api '
                                                                                                 '(verified '
                                                                                                 '2026-10-28)'},
 ('seller_api_notifications', 'GET /notifications/v1/destinations/{destinationId}'): {'read_only': True,
                                                                                      'rate': 1.0,
                                                                                      'burst': 5,
                                                                                      'quota_source': 'docs/references/official_models/notifications-api-model/notifications.json#getDestination '
                                                                                                      'usage '
                                                                                                      'plan',
                                                                                      'authority': 'operator',
                                                                                      'sensitive_response': True,
                                                                                      'response_mode': 'redacted',
                                                                                      'grantless': True,
                                                                                      'notes': 'Returns '
                                                                                               'information '
                                                                                               'about the '
                                                                                               'destination '
                                                                                               'that you '
                                                                                               'specify. The '
                                                                                               '`getDestination` '
                                                                                               'operation is '
                                                                                               'grantless. '
                                                                                               'For more '
                                                                                               'information, '
                                                                                               'refer to '
                                                                                               '[Grantless '
                                                                                               'Operations](https://developer-docs.amazon.com/sp-api/docs/grantless-operations) '
                                                                                               'in the '
                                                                                               'Selling '
                                                                                               'Partner API '
                                                                                               'Developer '
                                                                                               'Guide.',
                                                                                      'grantless_scope': 'sellingpartnerapi::notifications',
                                                                                      'grantless_scope_source': 'https://developer-docs.amazon.com/sp-api/docs/connecting-to-the-selling-partner-api '
                                                                                                                '(verified '
                                                                                                                '2026-10-28)'},
 ('seller_api_notifications', 'DELETE /notifications/v1/destinations/{destinationId}'): {'read_only': False,
                                                                                         'rate': 1.0,
                                                                                         'burst': 5,
                                                                                         'quota_source': 'docs/references/official_models/notifications-api-model/notifications.json#deleteDestination '
                                                                                                         'usage '
                                                                                                         'plan',
                                                                                         'authority': 'operator',
                                                                                         'sensitive_response': True,
                                                                                         'response_mode': 'redacted',
                                                                                         'grantless': True,
                                                                                         'constraints': ['Require '
                                                                                                         'explicit '
                                                                                                         'requested '
                                                                                                         'action '
                                                                                                         'and '
                                                                                                         'durable '
                                                                                                         'idempotency; '
                                                                                                         'never '
                                                                                                         'replay '
                                                                                                         'an '
                                                                                                         'uncertain '
                                                                                                         'write.',
                                                                                                         'Provider '
                                                                                                         'acceptance '
                                                                                                         'or '
                                                                                                         'a '
                                                                                                         'receipt '
                                                                                                         'is '
                                                                                                         'not '
                                                                                                         'proof '
                                                                                                         'of '
                                                                                                         'completed '
                                                                                                         'business '
                                                                                                         'effect.'],
                                                                                         'notes': 'Deletes '
                                                                                                  'the '
                                                                                                  'destination '
                                                                                                  'that you '
                                                                                                  'specify. '
                                                                                                  'The '
                                                                                                  '`deleteDestination` '
                                                                                                  'operation '
                                                                                                  'is '
                                                                                                  'grantless. '
                                                                                                  'For more '
                                                                                                  'information, '
                                                                                                  'refer to '
                                                                                                  '[Grantless '
                                                                                                  'Operations](https://developer-docs.amazon.com/sp-api/docs/grantless-operations) '
                                                                                                  'in the '
                                                                                                  'Selling '
                                                                                                  'Partner '
                                                                                                  'API '
                                                                                                  'Developer '
                                                                                                  'Guide.',
                                                                                         'readback': {'operation_key': 'GET '
                                                                                                                       '/notifications/v1/destinations/{destinationId}',
                                                                                                      'path_bindings': {'destinationId': 'path.destinationId'},
                                                                                                      'query_bindings': {}},
                                                                                         'grantless_scope': 'sellingpartnerapi::notifications',
                                                                                         'grantless_scope_source': 'https://developer-docs.amazon.com/sp-api/docs/connecting-to-the-selling-partner-api '
                                                                                                                   '(verified '
                                                                                                                   '2026-10-28)'},
 ('seller_api_seller_wallet', 'GET /finances/transfers/wallet/2024-03-01/accounts'): {'read_only': True,
                                                                                      'rate': 0.1,
                                                                                      'burst': 1,
                                                                                      'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#listAccounts '
                                                                                                      'conservative '
                                                                                                      'fallback: '
                                                                                                      'model '
                                                                                                      'has '
                                                                                                      'no '
                                                                                                      'numeric '
                                                                                                      'usage '
                                                                                                      'plan',
                                                                                      'authority': 'seller',
                                                                                      'sensitive_response': True,
                                                                                      'response_mode': 'redacted',
                                                                                      'notes': 'Get Seller '
                                                                                               'Wallet '
                                                                                               'accounts for '
                                                                                               'a seller.'},
 ('seller_api_seller_wallet', 'GET /finances/transfers/wallet/2024-03-01/accounts/{accountId}'): {'read_only': True,
                                                                                                  'rate': 0.1,
                                                                                                  'burst': 1,
                                                                                                  'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#getAccount '
                                                                                                                  'conservative '
                                                                                                                  'fallback: '
                                                                                                                  'model '
                                                                                                                  'has '
                                                                                                                  'no '
                                                                                                                  'numeric '
                                                                                                                  'usage '
                                                                                                                  'plan',
                                                                                                  'authority': 'seller',
                                                                                                  'sensitive_response': True,
                                                                                                  'response_mode': 'redacted',
                                                                                                  'notes': 'Retrieve '
                                                                                                           'a '
                                                                                                           'Seller '
                                                                                                           'Wallet '
                                                                                                           'bank '
                                                                                                           'account '
                                                                                                           'by '
                                                                                                           'Amazon '
                                                                                                           'account '
                                                                                                           'identifier.'},
 ('seller_api_seller_wallet', 'GET /finances/transfers/wallet/2024-03-01/accounts/{accountId}/balance'): {'read_only': True,
                                                                                                          'rate': 0.1,
                                                                                                          'burst': 1,
                                                                                                          'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#listAccountBalances '
                                                                                                                          'conservative '
                                                                                                                          'fallback: '
                                                                                                                          'model '
                                                                                                                          'has '
                                                                                                                          'no '
                                                                                                                          'numeric '
                                                                                                                          'usage '
                                                                                                                          'plan',
                                                                                                          'authority': 'seller',
                                                                                                          'sensitive_response': True,
                                                                                                          'response_mode': 'redacted',
                                                                                                          'notes': 'Retrieve '
                                                                                                                   'the '
                                                                                                                   'balance '
                                                                                                                   'in '
                                                                                                                   'a '
                                                                                                                   'given '
                                                                                                                   'Seller '
                                                                                                                   'Wallet '
                                                                                                                   'bank '
                                                                                                                   'account.'},
 ('seller_api_seller_wallet', 'GET /finances/transfers/wallet/2024-03-01/transferPreview'): {'read_only': True,
                                                                                             'rate': 0.1,
                                                                                             'burst': 1,
                                                                                             'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#getTransferPreview '
                                                                                                             'conservative '
                                                                                                             'fallback: '
                                                                                                             'model '
                                                                                                             'has '
                                                                                                             'no '
                                                                                                             'numeric '
                                                                                                             'usage '
                                                                                                             'plan',
                                                                                             'authority': 'seller',
                                                                                             'sensitive_response': True,
                                                                                             'response_mode': 'redacted',
                                                                                             'notes': 'Retrieve '
                                                                                                      'a '
                                                                                                      'list '
                                                                                                      'of '
                                                                                                      'potential '
                                                                                                      'fees '
                                                                                                      'on a '
                                                                                                      'transaction.'},
 ('seller_api_seller_wallet', 'GET /finances/transfers/wallet/2024-03-01/transactions'): {'read_only': True,
                                                                                          'rate': 0.1,
                                                                                          'burst': 1,
                                                                                          'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#listAccountTransactions '
                                                                                                          'conservative '
                                                                                                          'fallback: '
                                                                                                          'model '
                                                                                                          'has '
                                                                                                          'no '
                                                                                                          'numeric '
                                                                                                          'usage '
                                                                                                          'plan',
                                                                                          'authority': 'seller',
                                                                                          'sensitive_response': True,
                                                                                          'response_mode': 'redacted',
                                                                                          'notes': 'Retrieve '
                                                                                                   'a list '
                                                                                                   'of '
                                                                                                   'transactions '
                                                                                                   'for a '
                                                                                                   'given '
                                                                                                   'Seller '
                                                                                                   'Wallet '
                                                                                                   'bank '
                                                                                                   'account.'},
 ('seller_api_seller_wallet', 'POST /finances/transfers/wallet/2024-03-01/transactions'): {'read_only': False,
                                                                                           'rate': 0.1,
                                                                                           'burst': 1,
                                                                                           'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#createTransaction '
                                                                                                           'conservative '
                                                                                                           'fallback: '
                                                                                                           'model '
                                                                                                           'has '
                                                                                                           'no '
                                                                                                           'numeric '
                                                                                                           'usage '
                                                                                                           'plan',
                                                                                           'authority': 'seller',
                                                                                           'sensitive_response': True,
                                                                                           'response_mode': 'redacted',
                                                                                           'constraints': ['Require '
                                                                                                           'explicit '
                                                                                                           'requested '
                                                                                                           'action '
                                                                                                           'and '
                                                                                                           'durable '
                                                                                                           'idempotency; '
                                                                                                           'never '
                                                                                                           'replay '
                                                                                                           'an '
                                                                                                           'uncertain '
                                                                                                           'write.',
                                                                                                           'Provider '
                                                                                                           'acceptance '
                                                                                                           'or '
                                                                                                           'a '
                                                                                                           'receipt '
                                                                                                           'is '
                                                                                                           'not '
                                                                                                           'proof '
                                                                                                           'of '
                                                                                                           'completed '
                                                                                                           'business '
                                                                                                           'effect.',
                                                                                                           'Bind '
                                                                                                           'explicit '
                                                                                                           'authorization '
                                                                                                           'and '
                                                                                                           'idempotency '
                                                                                                           'to '
                                                                                                           'exact '
                                                                                                           'accounts, '
                                                                                                           'amounts/currencies '
                                                                                                           'or '
                                                                                                           'schedule '
                                                                                                           'payment '
                                                                                                           'rule, '
                                                                                                           'recurrence, '
                                                                                                           'and '
                                                                                                           'fees.',
                                                                                                           'Transaction '
                                                                                                           'callback '
                                                                                                           'consent '
                                                                                                           'is '
                                                                                                           'required '
                                                                                                           'when '
                                                                                                           'returned; '
                                                                                                           'a '
                                                                                                           'transaction '
                                                                                                           'receipt '
                                                                                                           'does '
                                                                                                           'not '
                                                                                                           'prove '
                                                                                                           'approval '
                                                                                                           'or '
                                                                                                           'settlement.'],
                                                                                           'money_movement': True,
                                                                                           'blocked_reason': 'Wallet '
                                                                                                             'destination '
                                                                                                             'and '
                                                                                                             'amount '
                                                                                                             'signature '
                                                                                                             'canonicalization '
                                                                                                             'and '
                                                                                                             'bank-account '
                                                                                                             'encryption '
                                                                                                             'are '
                                                                                                             'unspecified '
                                                                                                             'in '
                                                                                                             'pinned '
                                                                                                             'models. '
                                                                                                             'Official '
                                                                                                             'TPP '
                                                                                                             'guidance '
                                                                                                             'describes '
                                                                                                             'separate '
                                                                                                             'RFC '
                                                                                                             '9421 '
                                                                                                             'PSD2 '
                                                                                                             'signatures, '
                                                                                                             'not '
                                                                                                             'these '
                                                                                                             'two '
                                                                                                             'required '
                                                                                                             'wallet '
                                                                                                             'headers. '
                                                                                                             'An '
                                                                                                             'isolated '
                                                                                                             'verified '
                                                                                                             'wallet '
                                                                                                             'signing/encryption '
                                                                                                             'adapter '
                                                                                                             'is '
                                                                                                             'required.',
                                                                                           'notes': 'Create '
                                                                                                    'a '
                                                                                                    'transaction '
                                                                                                    'request '
                                                                                                    'from a '
                                                                                                    'Seller '
                                                                                                    'Wallet '
                                                                                                    'account '
                                                                                                    'to '
                                                                                                    'another '
                                                                                                    'customer-provided '
                                                                                                    'account.',
                                                                                           'readback': {'operation_key': 'GET '
                                                                                                                         '/finances/transfers/wallet/2024-03-01/transactions/{transactionId}',
                                                                                                        'path_bindings': {'transactionId': 'response.transaction.transactionId'},
                                                                                                        'query_bindings': {'marketplaceId': 'query.marketplaceId'}}},
 ('seller_api_seller_wallet', 'GET /finances/transfers/wallet/2024-03-01/transactions/{transactionId}'): {'read_only': True,
                                                                                                          'rate': 0.1,
                                                                                                          'burst': 1,
                                                                                                          'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#getTransaction '
                                                                                                                          'conservative '
                                                                                                                          'fallback: '
                                                                                                                          'model '
                                                                                                                          'has '
                                                                                                                          'no '
                                                                                                                          'numeric '
                                                                                                                          'usage '
                                                                                                                          'plan',
                                                                                                          'authority': 'seller',
                                                                                                          'sensitive_response': True,
                                                                                                          'response_mode': 'redacted',
                                                                                                          'notes': 'Find '
                                                                                                                   'a '
                                                                                                                   'transaction '
                                                                                                                   'by '
                                                                                                                   'the '
                                                                                                                   'Amazon '
                                                                                                                   'transaction '
                                                                                                                   'identifier.'},
 ('seller_api_seller_wallet', 'GET /finances/transfers/wallet/2024-03-01/transferSchedules'): {'read_only': True,
                                                                                               'rate': 0.1,
                                                                                               'burst': 1,
                                                                                               'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#listTransferSchedules '
                                                                                                               'conservative '
                                                                                                               'fallback: '
                                                                                                               'model '
                                                                                                               'has '
                                                                                                               'no '
                                                                                                               'numeric '
                                                                                                               'usage '
                                                                                                               'plan',
                                                                                               'authority': 'seller',
                                                                                               'sensitive_response': True,
                                                                                               'response_mode': 'redacted',
                                                                                               'notes': 'Retrieve '
                                                                                                        'transfer '
                                                                                                        'schedules '
                                                                                                        'of '
                                                                                                        'a '
                                                                                                        'Seller '
                                                                                                        'Wallet '
                                                                                                        'bank '
                                                                                                        'account.'},
 ('seller_api_seller_wallet', 'POST /finances/transfers/wallet/2024-03-01/transferSchedules'): {'read_only': False,
                                                                                                'rate': 0.1,
                                                                                                'burst': 1,
                                                                                                'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#createTransferSchedule '
                                                                                                                'conservative '
                                                                                                                'fallback: '
                                                                                                                'model '
                                                                                                                'has '
                                                                                                                'no '
                                                                                                                'numeric '
                                                                                                                'usage '
                                                                                                                'plan',
                                                                                                'authority': 'seller',
                                                                                                'sensitive_response': True,
                                                                                                'response_mode': 'redacted',
                                                                                                'constraints': ['Require '
                                                                                                                'explicit '
                                                                                                                'requested '
                                                                                                                'action '
                                                                                                                'and '
                                                                                                                'durable '
                                                                                                                'idempotency; '
                                                                                                                'never '
                                                                                                                'replay '
                                                                                                                'an '
                                                                                                                'uncertain '
                                                                                                                'write.',
                                                                                                                'Provider '
                                                                                                                'acceptance '
                                                                                                                'or '
                                                                                                                'a '
                                                                                                                'receipt '
                                                                                                                'is '
                                                                                                                'not '
                                                                                                                'proof '
                                                                                                                'of '
                                                                                                                'completed '
                                                                                                                'business '
                                                                                                                'effect.',
                                                                                                                'Bind '
                                                                                                                'explicit '
                                                                                                                'authorization '
                                                                                                                'and '
                                                                                                                'idempotency '
                                                                                                                'to '
                                                                                                                'exact '
                                                                                                                'accounts, '
                                                                                                                'amounts/currencies '
                                                                                                                'or '
                                                                                                                'schedule '
                                                                                                                'payment '
                                                                                                                'rule, '
                                                                                                                'recurrence, '
                                                                                                                'and '
                                                                                                                'fees.',
                                                                                                                'Transaction '
                                                                                                                'callback '
                                                                                                                'consent '
                                                                                                                'is '
                                                                                                                'required '
                                                                                                                'when '
                                                                                                                'returned; '
                                                                                                                'a '
                                                                                                                'transaction '
                                                                                                                'receipt '
                                                                                                                'does '
                                                                                                                'not '
                                                                                                                'prove '
                                                                                                                'approval '
                                                                                                                'or '
                                                                                                                'settlement.'],
                                                                                                'money_movement': True,
                                                                                                'blocked_reason': 'Wallet '
                                                                                                                  'destination '
                                                                                                                  'and '
                                                                                                                  'amount '
                                                                                                                  'signature '
                                                                                                                  'canonicalization '
                                                                                                                  'and '
                                                                                                                  'bank-account '
                                                                                                                  'encryption '
                                                                                                                  'are '
                                                                                                                  'unspecified '
                                                                                                                  'in '
                                                                                                                  'pinned '
                                                                                                                  'models. '
                                                                                                                  'Official '
                                                                                                                  'TPP '
                                                                                                                  'guidance '
                                                                                                                  'describes '
                                                                                                                  'separate '
                                                                                                                  'RFC '
                                                                                                                  '9421 '
                                                                                                                  'PSD2 '
                                                                                                                  'signatures, '
                                                                                                                  'not '
                                                                                                                  'these '
                                                                                                                  'two '
                                                                                                                  'required '
                                                                                                                  'wallet '
                                                                                                                  'headers. '
                                                                                                                  'An '
                                                                                                                  'isolated '
                                                                                                                  'verified '
                                                                                                                  'wallet '
                                                                                                                  'signing/encryption '
                                                                                                                  'adapter '
                                                                                                                  'is '
                                                                                                                  'required.',
                                                                                                'notes': 'Create '
                                                                                                         'a '
                                                                                                         'transfer '
                                                                                                         'schedule '
                                                                                                         'request '
                                                                                                         'from '
                                                                                                         'a '
                                                                                                         'Seller '
                                                                                                         'Wallet '
                                                                                                         'account '
                                                                                                         'to '
                                                                                                         'another '
                                                                                                         'customer-provided '
                                                                                                         'account.',
                                                                                                'readback': {'operation_key': 'GET '
                                                                                                                              '/finances/transfers/wallet/2024-03-01/transferSchedules/{transferScheduleId}',
                                                                                                             'path_bindings': {'transferScheduleId': 'response.transferScheduleId'},
                                                                                                             'query_bindings': {'marketplaceId': 'query.marketplaceId'}}},
 ('seller_api_seller_wallet', 'PUT /finances/transfers/wallet/2024-03-01/transferSchedules'): {'read_only': False,
                                                                                               'rate': 0.1,
                                                                                               'burst': 1,
                                                                                               'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#updateTransferSchedule '
                                                                                                               'conservative '
                                                                                                               'fallback: '
                                                                                                               'model '
                                                                                                               'has '
                                                                                                               'no '
                                                                                                               'numeric '
                                                                                                               'usage '
                                                                                                               'plan',
                                                                                               'authority': 'seller',
                                                                                               'sensitive_response': True,
                                                                                               'response_mode': 'redacted',
                                                                                               'constraints': ['Require '
                                                                                                               'explicit '
                                                                                                               'requested '
                                                                                                               'action '
                                                                                                               'and '
                                                                                                               'durable '
                                                                                                               'idempotency; '
                                                                                                               'never '
                                                                                                               'replay '
                                                                                                               'an '
                                                                                                               'uncertain '
                                                                                                               'write.',
                                                                                                               'Provider '
                                                                                                               'acceptance '
                                                                                                               'or '
                                                                                                               'a '
                                                                                                               'receipt '
                                                                                                               'is '
                                                                                                               'not '
                                                                                                               'proof '
                                                                                                               'of '
                                                                                                               'completed '
                                                                                                               'business '
                                                                                                               'effect.',
                                                                                                               'Bind '
                                                                                                               'explicit '
                                                                                                               'authorization '
                                                                                                               'and '
                                                                                                               'idempotency '
                                                                                                               'to '
                                                                                                               'exact '
                                                                                                               'accounts, '
                                                                                                               'amounts/currencies '
                                                                                                               'or '
                                                                                                               'schedule '
                                                                                                               'payment '
                                                                                                               'rule, '
                                                                                                               'recurrence, '
                                                                                                               'and '
                                                                                                               'fees.',
                                                                                                               'Transaction '
                                                                                                               'callback '
                                                                                                               'consent '
                                                                                                               'is '
                                                                                                               'required '
                                                                                                               'when '
                                                                                                               'returned; '
                                                                                                               'a '
                                                                                                               'transaction '
                                                                                                               'receipt '
                                                                                                               'does '
                                                                                                               'not '
                                                                                                               'prove '
                                                                                                               'approval '
                                                                                                               'or '
                                                                                                               'settlement.'],
                                                                                               'money_movement': True,
                                                                                               'blocked_reason': 'Wallet '
                                                                                                                 'destination '
                                                                                                                 'and '
                                                                                                                 'amount '
                                                                                                                 'signature '
                                                                                                                 'canonicalization '
                                                                                                                 'and '
                                                                                                                 'bank-account '
                                                                                                                 'encryption '
                                                                                                                 'are '
                                                                                                                 'unspecified '
                                                                                                                 'in '
                                                                                                                 'pinned '
                                                                                                                 'models. '
                                                                                                                 'Official '
                                                                                                                 'TPP '
                                                                                                                 'guidance '
                                                                                                                 'describes '
                                                                                                                 'separate '
                                                                                                                 'RFC '
                                                                                                                 '9421 '
                                                                                                                 'PSD2 '
                                                                                                                 'signatures, '
                                                                                                                 'not '
                                                                                                                 'these '
                                                                                                                 'two '
                                                                                                                 'required '
                                                                                                                 'wallet '
                                                                                                                 'headers. '
                                                                                                                 'An '
                                                                                                                 'isolated '
                                                                                                                 'verified '
                                                                                                                 'wallet '
                                                                                                                 'signing/encryption '
                                                                                                                 'adapter '
                                                                                                                 'is '
                                                                                                                 'required.',
                                                                                               'notes': 'Update '
                                                                                                        'transfer '
                                                                                                        'schedule '
                                                                                                        'information. '
                                                                                                        'Returns '
                                                                                                        'a '
                                                                                                        'transfer '
                                                                                                        'belonging '
                                                                                                        'to '
                                                                                                        'the '
                                                                                                        'updated '
                                                                                                        'scheduled '
                                                                                                        'transfer '
                                                                                                        'request.',
                                                                                               'readback': {'operation_key': 'GET '
                                                                                                                             '/finances/transfers/wallet/2024-03-01/transferSchedules/{transferScheduleId}',
                                                                                                            'path_bindings': {'transferScheduleId': 'body.transferScheduleId'},
                                                                                                            'query_bindings': {'marketplaceId': 'query.marketplaceId'}}},
 ('seller_api_seller_wallet', 'GET /finances/transfers/wallet/2024-03-01/transferSchedules/{transferScheduleId}'): {'read_only': True,
                                                                                                                    'rate': 0.1,
                                                                                                                    'burst': 1,
                                                                                                                    'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#getTransferSchedule '
                                                                                                                                    'conservative '
                                                                                                                                    'fallback: '
                                                                                                                                    'model '
                                                                                                                                    'has '
                                                                                                                                    'no '
                                                                                                                                    'numeric '
                                                                                                                                    'usage '
                                                                                                                                    'plan',
                                                                                                                    'authority': 'seller',
                                                                                                                    'sensitive_response': True,
                                                                                                                    'response_mode': 'redacted',
                                                                                                                    'notes': 'Find '
                                                                                                                             'a '
                                                                                                                             'particular '
                                                                                                                             'Amazon '
                                                                                                                             'Seller '
                                                                                                                             'Wallet '
                                                                                                                             'account '
                                                                                                                             'transfer '
                                                                                                                             'schedule.'},
 ('seller_api_seller_wallet', 'DELETE /finances/transfers/wallet/2024-03-01/transferSchedules/{transferScheduleId}'): {'read_only': False,
                                                                                                                       'rate': 0.1,
                                                                                                                       'burst': 1,
                                                                                                                       'quota_source': 'docs/references/official_models/seller-wallet-api-model/sellerWallet_2024-03-01.json#deleteScheduleTransaction '
                                                                                                                                       'conservative '
                                                                                                                                       'fallback: '
                                                                                                                                       'model '
                                                                                                                                       'has '
                                                                                                                                       'no '
                                                                                                                                       'numeric '
                                                                                                                                       'usage '
                                                                                                                                       'plan',
                                                                                                                       'authority': 'seller',
                                                                                                                       'sensitive_response': True,
                                                                                                                       'response_mode': 'redacted',
                                                                                                                       'constraints': ['Require '
                                                                                                                                       'explicit '
                                                                                                                                       'requested '
                                                                                                                                       'action '
                                                                                                                                       'and '
                                                                                                                                       'durable '
                                                                                                                                       'idempotency; '
                                                                                                                                       'never '
                                                                                                                                       'replay '
                                                                                                                                       'an '
                                                                                                                                       'uncertain '
                                                                                                                                       'write.',
                                                                                                                                       'Provider '
                                                                                                                                       'acceptance '
                                                                                                                                       'or '
                                                                                                                                       'a '
                                                                                                                                       'receipt '
                                                                                                                                       'is '
                                                                                                                                       'not '
                                                                                                                                       'proof '
                                                                                                                                       'of '
                                                                                                                                       'completed '
                                                                                                                                       'business '
                                                                                                                                       'effect.'],
                                                                                                                       'money_movement': True,
                                                                                                                       'notes': 'Delete '
                                                                                                                                'a '
                                                                                                                                'transaction '
                                                                                                                                'request '
                                                                                                                                'that '
                                                                                                                                'is '
                                                                                                                                'scheduled '
                                                                                                                                'from '
                                                                                                                                'Amazon '
                                                                                                                                'Seller '
                                                                                                                                'Wallet '
                                                                                                                                'account '
                                                                                                                                'to '
                                                                                                                                'another '
                                                                                                                                'customer-provided '
                                                                                                                                'account.',
                                                                                                                       'readback': {'operation_key': 'GET '
                                                                                                                                                     '/finances/transfers/wallet/2024-03-01/transferSchedules/{transferScheduleId}',
                                                                                                                                    'path_bindings': {'transferScheduleId': 'path.transferScheduleId'},
                                                                                                                                    'query_bindings': {'marketplaceId': 'query.marketplaceId'}}},
 ('seller_api_services', 'GET /service/v1/serviceJobs/{serviceJobId}'): {'read_only': True,
                                                                         'rate': 20.0,
                                                                         'burst': 40,
                                                                         'quota_source': 'docs/references/official_models/services-api-model/services.json#getServiceJobByServiceJobId '
                                                                                         'usage plan',
                                                                         'authority': 'seller',
                                                                         'sensitive_response': True,
                                                                         'response_mode': 'redacted',
                                                                         'notes': 'Gets details of service '
                                                                                  'job indicated by the '
                                                                                  'provided `serviceJobID`.'},
 ('seller_api_services', 'PUT /service/v1/serviceJobs/{serviceJobId}/cancellations'): {'read_only': False,
                                                                                       'rate': 5.0,
                                                                                       'burst': 20,
                                                                                       'quota_source': 'docs/references/official_models/services-api-model/services.json#cancelServiceJobByServiceJobId '
                                                                                                       'usage '
                                                                                                       'plan',
                                                                                       'authority': 'seller',
                                                                                       'sensitive_response': True,
                                                                                       'response_mode': 'redacted',
                                                                                       'constraints': ['Require '
                                                                                                       'explicit '
                                                                                                       'requested '
                                                                                                       'action '
                                                                                                       'and '
                                                                                                       'durable '
                                                                                                       'idempotency; '
                                                                                                       'never '
                                                                                                       'replay '
                                                                                                       'an '
                                                                                                       'uncertain '
                                                                                                       'write.',
                                                                                                       'Provider '
                                                                                                       'acceptance '
                                                                                                       'or a '
                                                                                                       'receipt '
                                                                                                       'is '
                                                                                                       'not '
                                                                                                       'proof '
                                                                                                       'of '
                                                                                                       'completed '
                                                                                                       'business '
                                                                                                       'effect.'],
                                                                                       'notes': 'Cancels the '
                                                                                                'service job '
                                                                                                'indicated '
                                                                                                'by the '
                                                                                                'service job '
                                                                                                'identifier '
                                                                                                'specified.',
                                                                                       'readback': {'operation_key': 'GET '
                                                                                                                     '/service/v1/serviceJobs/{serviceJobId}',
                                                                                                    'path_bindings': {'serviceJobId': 'path.serviceJobId'},
                                                                                                    'query_bindings': {}}},
 ('seller_api_services', 'PUT /service/v1/serviceJobs/{serviceJobId}/completions'): {'read_only': False,
                                                                                     'rate': 5.0,
                                                                                     'burst': 20,
                                                                                     'quota_source': 'docs/references/official_models/services-api-model/services.json#completeServiceJobByServiceJobId '
                                                                                                     'usage '
                                                                                                     'plan',
                                                                                     'authority': 'seller',
                                                                                     'sensitive_response': True,
                                                                                     'response_mode': 'redacted',
                                                                                     'constraints': ['Require '
                                                                                                     'explicit '
                                                                                                     'requested '
                                                                                                     'action '
                                                                                                     'and '
                                                                                                     'durable '
                                                                                                     'idempotency; '
                                                                                                     'never '
                                                                                                     'replay '
                                                                                                     'an '
                                                                                                     'uncertain '
                                                                                                     'write.',
                                                                                                     'Provider '
                                                                                                     'acceptance '
                                                                                                     'or a '
                                                                                                     'receipt '
                                                                                                     'is not '
                                                                                                     'proof '
                                                                                                     'of '
                                                                                                     'completed '
                                                                                                     'business '
                                                                                                     'effect.'],
                                                                                     'notes': 'Completes the '
                                                                                              'service job '
                                                                                              'indicated by '
                                                                                              'the service '
                                                                                              'job '
                                                                                              'identifier '
                                                                                              'specified.',
                                                                                     'readback': {'operation_key': 'GET '
                                                                                                                   '/service/v1/serviceJobs/{serviceJobId}',
                                                                                                  'path_bindings': {'serviceJobId': 'path.serviceJobId'},
                                                                                                  'query_bindings': {}}},
 ('seller_api_services', 'GET /service/v1/serviceJobs'): {'read_only': True,
                                                          'rate': 10.0,
                                                          'burst': 40,
                                                          'quota_source': 'docs/references/official_models/services-api-model/services.json#getServiceJobs '
                                                                          'usage plan',
                                                          'authority': 'seller',
                                                          'sensitive_response': True,
                                                          'response_mode': 'redacted',
                                                          'notes': 'Gets service job details for the '
                                                                   'specified filter query.'},
 ('seller_api_services', 'POST /service/v1/serviceJobs/{serviceJobId}/appointments'): {'read_only': False,
                                                                                       'rate': 5.0,
                                                                                       'burst': 20,
                                                                                       'quota_source': 'docs/references/official_models/services-api-model/services.json#addAppointmentForServiceJobByServiceJobId '
                                                                                                       'usage '
                                                                                                       'plan',
                                                                                       'authority': 'seller',
                                                                                       'sensitive_response': True,
                                                                                       'response_mode': 'redacted',
                                                                                       'constraints': ['Require '
                                                                                                       'explicit '
                                                                                                       'requested '
                                                                                                       'action '
                                                                                                       'and '
                                                                                                       'durable '
                                                                                                       'idempotency; '
                                                                                                       'never '
                                                                                                       'replay '
                                                                                                       'an '
                                                                                                       'uncertain '
                                                                                                       'write.',
                                                                                                       'Provider '
                                                                                                       'acceptance '
                                                                                                       'or a '
                                                                                                       'receipt '
                                                                                                       'is '
                                                                                                       'not '
                                                                                                       'proof '
                                                                                                       'of '
                                                                                                       'completed '
                                                                                                       'business '
                                                                                                       'effect.'],
                                                                                       'notes': 'Adds an '
                                                                                                'appointment '
                                                                                                'to the '
                                                                                                'service job '
                                                                                                'indicated '
                                                                                                'by the '
                                                                                                'service job '
                                                                                                'identifier '
                                                                                                'specified.',
                                                                                       'readback': {'operation_key': 'GET '
                                                                                                                     '/service/v1/serviceJobs/{serviceJobId}',
                                                                                                    'path_bindings': {'serviceJobId': 'path.serviceJobId'},
                                                                                                    'query_bindings': {}}},
 ('seller_api_services', 'POST /service/v1/serviceJobs/{serviceJobId}/appointments/{appointmentId}'): {'read_only': False,
                                                                                                       'rate': 5.0,
                                                                                                       'burst': 20,
                                                                                                       'quota_source': 'docs/references/official_models/services-api-model/services.json#rescheduleAppointmentForServiceJobByServiceJobId '
                                                                                                                       'usage '
                                                                                                                       'plan',
                                                                                                       'authority': 'seller',
                                                                                                       'sensitive_response': True,
                                                                                                       'response_mode': 'redacted',
                                                                                                       'constraints': ['Require '
                                                                                                                       'explicit '
                                                                                                                       'requested '
                                                                                                                       'action '
                                                                                                                       'and '
                                                                                                                       'durable '
                                                                                                                       'idempotency; '
                                                                                                                       'never '
                                                                                                                       'replay '
                                                                                                                       'an '
                                                                                                                       'uncertain '
                                                                                                                       'write.',
                                                                                                                       'Provider '
                                                                                                                       'acceptance '
                                                                                                                       'or '
                                                                                                                       'a '
                                                                                                                       'receipt '
                                                                                                                       'is '
                                                                                                                       'not '
                                                                                                                       'proof '
                                                                                                                       'of '
                                                                                                                       'completed '
                                                                                                                       'business '
                                                                                                                       'effect.'],
                                                                                                       'notes': 'Reschedules '
                                                                                                                'an '
                                                                                                                'appointment '
                                                                                                                'for '
                                                                                                                'the '
                                                                                                                'service '
                                                                                                                'job '
                                                                                                                'indicated '
                                                                                                                'by '
                                                                                                                'the '
                                                                                                                'service '
                                                                                                                'job '
                                                                                                                'identifier '
                                                                                                                'specified.',
                                                                                                       'readback': {'operation_key': 'GET '
                                                                                                                                     '/service/v1/serviceJobs/{serviceJobId}',
                                                                                                                    'path_bindings': {'serviceJobId': 'path.serviceJobId'},
                                                                                                                    'query_bindings': {}}},
 ('seller_api_services', 'PUT /service/v1/serviceJobs/{serviceJobId}/appointments/{appointmentId}/resources'): {'read_only': False,
                                                                                                                'rate': 1.0,
                                                                                                                'burst': 2,
                                                                                                                'quota_source': 'docs/references/official_models/services-api-model/services.json#assignAppointmentResources '
                                                                                                                                'usage '
                                                                                                                                'plan',
                                                                                                                'authority': 'seller',
                                                                                                                'sensitive_response': True,
                                                                                                                'response_mode': 'redacted',
                                                                                                                'constraints': ['Require '
                                                                                                                                'explicit '
                                                                                                                                'requested '
                                                                                                                                'action '
                                                                                                                                'and '
                                                                                                                                'durable '
                                                                                                                                'idempotency; '
                                                                                                                                'never '
                                                                                                                                'replay '
                                                                                                                                'an '
                                                                                                                                'uncertain '
                                                                                                                                'write.',
                                                                                                                                'Provider '
                                                                                                                                'acceptance '
                                                                                                                                'or '
                                                                                                                                'a '
                                                                                                                                'receipt '
                                                                                                                                'is '
                                                                                                                                'not '
                                                                                                                                'proof '
                                                                                                                                'of '
                                                                                                                                'completed '
                                                                                                                                'business '
                                                                                                                                'effect.'],
                                                                                                                'notes': 'Assigns '
                                                                                                                         'new '
                                                                                                                         'resource(s) '
                                                                                                                         'or '
                                                                                                                         'overwrite/update '
                                                                                                                         'the '
                                                                                                                         'existing '
                                                                                                                         'one(s) '
                                                                                                                         'to '
                                                                                                                         'a '
                                                                                                                         'service '
                                                                                                                         'job '
                                                                                                                         'appointment.',
                                                                                                                'readback': {'operation_key': 'GET '
                                                                                                                                              '/service/v1/serviceJobs/{serviceJobId}',
                                                                                                                             'path_bindings': {'serviceJobId': 'path.serviceJobId'},
                                                                                                                             'query_bindings': {}}},
 ('seller_api_services', 'PUT /service/v1/serviceJobs/{serviceJobId}/appointments/{appointmentId}/fulfillment'): {'read_only': False,
                                                                                                                  'rate': 5.0,
                                                                                                                  'burst': 20,
                                                                                                                  'quota_source': 'docs/references/official_models/services-api-model/services.json#setAppointmentFulfillmentData '
                                                                                                                                  'usage '
                                                                                                                                  'plan',
                                                                                                                  'authority': 'seller',
                                                                                                                  'sensitive_response': True,
                                                                                                                  'response_mode': 'redacted',
                                                                                                                  'constraints': ['Require '
                                                                                                                                  'explicit '
                                                                                                                                  'requested '
                                                                                                                                  'action '
                                                                                                                                  'and '
                                                                                                                                  'durable '
                                                                                                                                  'idempotency; '
                                                                                                                                  'never '
                                                                                                                                  'replay '
                                                                                                                                  'an '
                                                                                                                                  'uncertain '
                                                                                                                                  'write.',
                                                                                                                                  'Provider '
                                                                                                                                  'acceptance '
                                                                                                                                  'or '
                                                                                                                                  'a '
                                                                                                                                  'receipt '
                                                                                                                                  'is '
                                                                                                                                  'not '
                                                                                                                                  'proof '
                                                                                                                                  'of '
                                                                                                                                  'completed '
                                                                                                                                  'business '
                                                                                                                                  'effect.'],
                                                                                                                  'notes': 'Updates '
                                                                                                                           'the '
                                                                                                                           'appointment '
                                                                                                                           'fulfillment '
                                                                                                                           'data '
                                                                                                                           'related '
                                                                                                                           'to '
                                                                                                                           'a '
                                                                                                                           'given '
                                                                                                                           '`jobID` '
                                                                                                                           'and '
                                                                                                                           '`appointmentID`.',
                                                                                                                  'readback': {'operation_key': 'GET '
                                                                                                                                                '/service/v1/serviceJobs/{serviceJobId}',
                                                                                                                               'path_bindings': {'serviceJobId': 'path.serviceJobId'},
                                                                                                                               'query_bindings': {}}},
 ('seller_api_services', 'POST /service/v1/serviceResources/{resourceId}/capacity/range'): {'read_only': True,
                                                                                            'rate': 5.0,
                                                                                            'burst': 20,
                                                                                            'quota_source': 'docs/references/official_models/services-api-model/services.json#getRangeSlotCapacity '
                                                                                                            'usage '
                                                                                                            'plan',
                                                                                            'authority': 'seller',
                                                                                            'sensitive_response': True,
                                                                                            'response_mode': 'redacted',
                                                                                            'notes': 'Provides '
                                                                                                     'capacity '
                                                                                                     'slots '
                                                                                                     'in a '
                                                                                                     'format '
                                                                                                     'similar '
                                                                                                     'to '
                                                                                                     'availability '
                                                                                                     'records.'},
 ('seller_api_services', 'POST /service/v1/serviceResources/{resourceId}/capacity/fixed'): {'read_only': True,
                                                                                            'rate': 5.0,
                                                                                            'burst': 20,
                                                                                            'quota_source': 'docs/references/official_models/services-api-model/services.json#getFixedSlotCapacity '
                                                                                                            'usage '
                                                                                                            'plan',
                                                                                            'authority': 'seller',
                                                                                            'sensitive_response': True,
                                                                                            'response_mode': 'redacted',
                                                                                            'notes': 'Provides '
                                                                                                     'capacity '
                                                                                                     'in '
                                                                                                     'fixed-size '
                                                                                                     'slots.'},
 ('seller_api_services', 'PUT /service/v1/serviceResources/{resourceId}/schedules'): {'read_only': False,
                                                                                      'rate': 5.0,
                                                                                      'burst': 20,
                                                                                      'quota_source': 'docs/references/official_models/services-api-model/services.json#updateSchedule '
                                                                                                      'usage '
                                                                                                      'plan',
                                                                                      'authority': 'seller',
                                                                                      'sensitive_response': True,
                                                                                      'response_mode': 'redacted',
                                                                                      'constraints': ['Require '
                                                                                                      'explicit '
                                                                                                      'requested '
                                                                                                      'action '
                                                                                                      'and '
                                                                                                      'durable '
                                                                                                      'idempotency; '
                                                                                                      'never '
                                                                                                      'replay '
                                                                                                      'an '
                                                                                                      'uncertain '
                                                                                                      'write.',
                                                                                                      'Provider '
                                                                                                      'acceptance '
                                                                                                      'or a '
                                                                                                      'receipt '
                                                                                                      'is '
                                                                                                      'not '
                                                                                                      'proof '
                                                                                                      'of '
                                                                                                      'completed '
                                                                                                      'business '
                                                                                                      'effect.'],
                                                                                      'notes': 'Update the '
                                                                                               'schedule of '
                                                                                               'the given '
                                                                                               'resource.'},
 ('seller_api_services', 'POST /service/v1/reservation'): {'read_only': False,
                                                           'rate': 5.0,
                                                           'burst': 20,
                                                           'quota_source': 'docs/references/official_models/services-api-model/services.json#createReservation '
                                                                           'usage plan',
                                                           'authority': 'seller',
                                                           'sensitive_response': True,
                                                           'response_mode': 'redacted',
                                                           'constraints': ['Require explicit requested '
                                                                           'action and durable idempotency; '
                                                                           'never replay an uncertain write.',
                                                                           'Provider acceptance or a receipt '
                                                                           'is not proof of completed '
                                                                           'business effect.'],
                                                           'notes': 'Create a reservation.'},
 ('seller_api_services', 'PUT /service/v1/reservation/{reservationId}'): {'read_only': False,
                                                                          'rate': 5.0,
                                                                          'burst': 20,
                                                                          'quota_source': 'docs/references/official_models/services-api-model/services.json#updateReservation '
                                                                                          'usage plan',
                                                                          'authority': 'seller',
                                                                          'sensitive_response': True,
                                                                          'response_mode': 'redacted',
                                                                          'constraints': ['Require explicit '
                                                                                          'requested action '
                                                                                          'and durable '
                                                                                          'idempotency; '
                                                                                          'never replay an '
                                                                                          'uncertain write.',
                                                                                          'Provider '
                                                                                          'acceptance or a '
                                                                                          'receipt is not '
                                                                                          'proof of '
                                                                                          'completed '
                                                                                          'business effect.'],
                                                                          'notes': 'Update a reservation.'},
 ('seller_api_services', 'DELETE /service/v1/reservation/{reservationId}'): {'read_only': False,
                                                                             'rate': 5.0,
                                                                             'burst': 20,
                                                                             'quota_source': 'docs/references/official_models/services-api-model/services.json#cancelReservation '
                                                                                             'usage plan',
                                                                             'authority': 'seller',
                                                                             'sensitive_response': True,
                                                                             'response_mode': 'redacted',
                                                                             'constraints': ['Require '
                                                                                             'explicit '
                                                                                             'requested '
                                                                                             'action and '
                                                                                             'durable '
                                                                                             'idempotency; '
                                                                                             'never replay '
                                                                                             'an uncertain '
                                                                                             'write.',
                                                                                             'Provider '
                                                                                             'acceptance or '
                                                                                             'a receipt is '
                                                                                             'not proof of '
                                                                                             'completed '
                                                                                             'business '
                                                                                             'effect.'],
                                                                             'notes': 'Cancel a '
                                                                                      'reservation.'},
 ('seller_api_services', 'GET /service/v1/serviceJobs/{serviceJobId}/appointmentSlots'): {'read_only': True,
                                                                                          'rate': 5.0,
                                                                                          'burst': 20,
                                                                                          'quota_source': 'docs/references/official_models/services-api-model/services.json#getAppointmmentSlotsByJobId '
                                                                                                          'usage '
                                                                                                          'plan',
                                                                                          'authority': 'seller',
                                                                                          'sensitive_response': True,
                                                                                          'response_mode': 'redacted',
                                                                                          'notes': 'Gets '
                                                                                                   'appointment '
                                                                                                   'slots '
                                                                                                   'for the '
                                                                                                   'service '
                                                                                                   'associated '
                                                                                                   'with the '
                                                                                                   'service '
                                                                                                   'job id '
                                                                                                   'specified.'},
 ('seller_api_services', 'GET /service/v1/appointmentSlots'): {'read_only': True,
                                                               'rate': 20.0,
                                                               'burst': 40,
                                                               'quota_source': 'docs/references/official_models/services-api-model/services.json#getAppointmentSlots '
                                                                               'usage plan',
                                                               'authority': 'seller',
                                                               'sensitive_response': True,
                                                               'response_mode': 'redacted',
                                                               'notes': 'Gets appointment slots as per the '
                                                                        'service context specified.'},
 ('seller_api_services', 'POST /service/v1/documents'): {'read_only': False,
                                                         'rate': 5.0,
                                                         'burst': 20,
                                                         'quota_source': 'docs/references/official_models/services-api-model/services.json#createServiceDocumentUploadDestination '
                                                                         'usage plan',
                                                         'authority': 'seller',
                                                         'sensitive_response': True,
                                                         'response_mode': 'redacted',
                                                         'constraints': ['Require explicit requested action '
                                                                         'and durable idempotency; never '
                                                                         'replay an uncertain write.',
                                                                         'Provider acceptance or a receipt '
                                                                         'is not proof of completed business '
                                                                         'effect.'],
                                                         'notes': 'Creates an upload destination.'},
 ('seller_api_shipment_invoicing', 'GET /fba/outbound/brazil/v0/shipments/{shipmentId}'): {'read_only': True,
                                                                                           'rate': 1.133,
                                                                                           'burst': 25,
                                                                                           'quota_source': 'docs/references/official_models/shipment-invoicing-api-model/shipmentInvoicingV0.json#getShipmentDetails '
                                                                                                           'usage '
                                                                                                           'plan',
                                                                                           'authority': 'seller',
                                                                                           'sensitive_response': True,
                                                                                           'response_mode': 'redacted',
                                                                                           'notes': 'Returns '
                                                                                                    'the '
                                                                                                    'shipment '
                                                                                                    'details '
                                                                                                    'required '
                                                                                                    'to '
                                                                                                    'issue '
                                                                                                    'an '
                                                                                                    'invoice '
                                                                                                    'for the '
                                                                                                    'specified '
                                                                                                    'shipment.'},
 ('seller_api_shipment_invoicing', 'POST /fba/outbound/brazil/v0/shipments/{shipmentId}/invoice'): {'read_only': False,
                                                                                                    'rate': 1.133,
                                                                                                    'burst': 25,
                                                                                                    'quota_source': 'docs/references/official_models/shipment-invoicing-api-model/shipmentInvoicingV0.json#submitInvoice '
                                                                                                                    'usage '
                                                                                                                    'plan',
                                                                                                    'authority': 'seller',
                                                                                                    'sensitive_response': True,
                                                                                                    'response_mode': 'redacted',
                                                                                                    'constraints': ['Require '
                                                                                                                    'explicit '
                                                                                                                    'requested '
                                                                                                                    'action '
                                                                                                                    'and '
                                                                                                                    'durable '
                                                                                                                    'idempotency; '
                                                                                                                    'never '
                                                                                                                    'replay '
                                                                                                                    'an '
                                                                                                                    'uncertain '
                                                                                                                    'write.',
                                                                                                                    'Provider '
                                                                                                                    'acceptance '
                                                                                                                    'or '
                                                                                                                    'a '
                                                                                                                    'receipt '
                                                                                                                    'is '
                                                                                                                    'not '
                                                                                                                    'proof '
                                                                                                                    'of '
                                                                                                                    'completed '
                                                                                                                    'business '
                                                                                                                    'effect.'],
                                                                                                    'notes': 'Submits '
                                                                                                             'a '
                                                                                                             'shipment '
                                                                                                             'invoice '
                                                                                                             'document '
                                                                                                             'for '
                                                                                                             'a '
                                                                                                             'given '
                                                                                                             'shipment.',
                                                                                                    'readback': {'operation_key': 'GET '
                                                                                                                                  '/fba/outbound/brazil/v0/shipments/{shipmentId}/invoice/status',
                                                                                                                 'path_bindings': {'shipmentId': 'path.shipmentId'},
                                                                                                                 'query_bindings': {}}},
 ('seller_api_shipment_invoicing', 'GET /fba/outbound/brazil/v0/shipments/{shipmentId}/invoice/status'): {'read_only': True,
                                                                                                          'rate': 1.133,
                                                                                                          'burst': 25,
                                                                                                          'quota_source': 'docs/references/official_models/shipment-invoicing-api-model/shipmentInvoicingV0.json#getInvoiceStatus '
                                                                                                                          'usage '
                                                                                                                          'plan',
                                                                                                          'authority': 'seller',
                                                                                                          'sensitive_response': True,
                                                                                                          'response_mode': 'redacted',
                                                                                                          'notes': 'Returns '
                                                                                                                   'the '
                                                                                                                   'invoice '
                                                                                                                   'status '
                                                                                                                   'for '
                                                                                                                   'the '
                                                                                                                   'shipment '
                                                                                                                   'you '
                                                                                                                   'specify.'},
 ('seller_api_solicitations', 'GET /solicitations/v1/orders/{amazonOrderId}'): {'read_only': True,
                                                                                'rate': 1.0,
                                                                                'burst': 5,
                                                                                'quota_source': 'docs/references/official_models/solicitations-api-model/solicitations.json#getSolicitationActionsForOrder '
                                                                                                'usage plan',
                                                                                'authority': 'seller',
                                                                                'sensitive_response': True,
                                                                                'response_mode': 'redacted',
                                                                                'notes': 'Returns a list of '
                                                                                         'solicitation types '
                                                                                         'that are available '
                                                                                         'for an order that '
                                                                                         'you specify. A '
                                                                                         'solicitation type '
                                                                                         'is represented by '
                                                                                         'an actions object, '
                                                                                         'which contains a '
                                                                                         'path and query '
                                                                                         'parameter(s). You '
                                                                                         'can use the path '
                                                                                         'and parameter(s) '
                                                                                         'to call an '
                                                                                         'operation that '
                                                                                         'sends a '
                                                                                         'solicitation. '
                                                                                         'Currently only the '
                                                                                         'productReviewAndSellerFeedbackSolicitation '
                                                                                         'solicitation type '
                                                                                         'is available.'},
 ('seller_api_solicitations', 'POST /solicitations/v1/orders/{amazonOrderId}/solicitations/productReviewAndSellerFeedback'): {'read_only': False,
                                                                                                                              'rate': 1.0,
                                                                                                                              'burst': 5,
                                                                                                                              'quota_source': 'docs/references/official_models/solicitations-api-model/solicitations.json#createProductReviewAndSellerFeedbackSolicitation '
                                                                                                                                              'usage '
                                                                                                                                              'plan',
                                                                                                                              'authority': 'seller',
                                                                                                                              'sensitive_response': True,
                                                                                                                              'response_mode': 'redacted',
                                                                                                                              'constraints': ['Require '
                                                                                                                                              'explicit '
                                                                                                                                              'requested '
                                                                                                                                              'action '
                                                                                                                                              'and '
                                                                                                                                              'durable '
                                                                                                                                              'idempotency; '
                                                                                                                                              'never '
                                                                                                                                              'replay '
                                                                                                                                              'an '
                                                                                                                                              'uncertain '
                                                                                                                                              'write.',
                                                                                                                                              'Provider '
                                                                                                                                              'acceptance '
                                                                                                                                              'or '
                                                                                                                                              'a '
                                                                                                                                              'receipt '
                                                                                                                                              'is '
                                                                                                                                              'not '
                                                                                                                                              'proof '
                                                                                                                                              'of '
                                                                                                                                              'completed '
                                                                                                                                              'business '
                                                                                                                                              'effect.'],
                                                                                                                              'communication': True,
                                                                                                                              'notes': 'Sends '
                                                                                                                                       'a '
                                                                                                                                       'solicitation '
                                                                                                                                       'to '
                                                                                                                                       'a '
                                                                                                                                       'buyer '
                                                                                                                                       'asking '
                                                                                                                                       'for '
                                                                                                                                       'seller '
                                                                                                                                       'feedback '
                                                                                                                                       'and '
                                                                                                                                       'a '
                                                                                                                                       'product '
                                                                                                                                       'review '
                                                                                                                                       'for '
                                                                                                                                       'the '
                                                                                                                                       'specified '
                                                                                                                                       'order. '
                                                                                                                                       'Send '
                                                                                                                                       'only '
                                                                                                                                       'one '
                                                                                                                                       'productReviewAndSellerFeedback '
                                                                                                                                       'or '
                                                                                                                                       'free '
                                                                                                                                       'form '
                                                                                                                                       'proactive '
                                                                                                                                       'message '
                                                                                                                                       'per '
                                                                                                                                       'order.'},
 ('seller_api_support', 'POST /support/2025-02-01/cases'): {'read_only': True,
                                                            'rate': 0.1,
                                                            'burst': 10,
                                                            'quota_source': 'docs/references/official_models/support-api-model/support_2025-02-01.json#listCases '
                                                                            'usage plan',
                                                            'authority': 'seller',
                                                            'sensitive_response': True,
                                                            'response_mode': 'redacted',
                                                            'notes': 'Retrieve support cases for a selling '
                                                                     'partner.'},
 ('seller_api_support', 'GET /support/2025-02-01/cases/{caseId}'): {'read_only': True,
                                                                    'rate': 0.1,
                                                                    'burst': 10,
                                                                    'quota_source': 'docs/references/official_models/support-api-model/support_2025-02-01.json#getCase '
                                                                                    'usage plan',
                                                                    'authority': 'seller',
                                                                    'sensitive_response': True,
                                                                    'response_mode': 'redacted',
                                                                    'notes': 'Retrieve a specific support '
                                                                             'case.'},
 ('seller_api_support', 'GET /support/2025-02-01/cases/{caseId}/contacts'): {'read_only': True,
                                                                             'rate': 0.1,
                                                                             'burst': 10,
                                                                             'quota_source': 'docs/references/official_models/support-api-model/support_2025-02-01.json#listContacts '
                                                                                             'usage plan',
                                                                             'authority': 'seller',
                                                                             'sensitive_response': True,
                                                                             'response_mode': 'redacted',
                                                                             'notes': 'Retrieve contacts for '
                                                                                      'a specific support '
                                                                                      'case.'},
 ('seller_api_uploads', 'POST /uploads/2020-11-01/uploadDestinations/{resource}'): {'read_only': False,
                                                                                    'rate': 10.0,
                                                                                    'burst': 10,
                                                                                    'quota_source': 'docs/references/official_models/uploads-api-model/uploads_2020-11-01.json#createUploadDestinationForResource '
                                                                                                    'usage '
                                                                                                    'plan',
                                                                                    'authority': 'seller',
                                                                                    'sensitive_response': True,
                                                                                    'response_mode': 'redacted',
                                                                                    'constraints': ['Require '
                                                                                                    'explicit '
                                                                                                    'requested '
                                                                                                    'action '
                                                                                                    'and '
                                                                                                    'durable '
                                                                                                    'idempotency; '
                                                                                                    'never '
                                                                                                    'replay '
                                                                                                    'an '
                                                                                                    'uncertain '
                                                                                                    'write.',
                                                                                                    'Provider '
                                                                                                    'acceptance '
                                                                                                    'or a '
                                                                                                    'receipt '
                                                                                                    'is not '
                                                                                                    'proof '
                                                                                                    'of '
                                                                                                    'completed '
                                                                                                    'business '
                                                                                                    'effect.'],
                                                                                    'notes': 'Creates an '
                                                                                             'upload '
                                                                                             'destination, '
                                                                                             'returning the '
                                                                                             'information '
                                                                                             'required to '
                                                                                             'upload a file '
                                                                                             'to the '
                                                                                             'destination '
                                                                                             'and to '
                                                                                             'programmatically '
                                                                                             'access the '
                                                                                             'file.'}}
