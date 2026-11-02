"""Contract boundary cases; execute during the combined implementation test phase."""
import unittest

from seller_backend.contracts import ContractError, OperationContract


class ContractTests(unittest.TestCase):
    def contract(self):
        return OperationContract({
            'swagger': '2.0',
            'definitions': {'Input': {'type': 'object', 'required': ['count'],
                'properties': {'count': {'type': 'integer', 'minimum': 1}},
                'additionalProperties': False}},
            'paths': {'/things/{id}': {'post': {'parameters': [
                {'name': 'id', 'in': 'path', 'required': True, 'type': 'string'},
                {'name': 'ids', 'in': 'query', 'type': 'array',
                 'items': {'type': 'string'}, 'collectionFormat': 'multi'},
                {'name': 'body', 'in': 'body', 'required': True,
                 'schema': {'$ref': '#/definitions/Input'}}]}}}}, 'POST', '/things/{id}')

    def test_local_ref_and_query_serialization(self):
        result = self.contract().prepare(path_parameters={'id': 'abc'},
            query={'ids': ['one', 'two']}, body={'count': 2})
        self.assertEqual(result.path, '/things/abc')
        self.assertEqual(result.query, (('ids', 'one'), ('ids', 'two')))

    def test_path_escape_is_rejected(self):
        for value in ['../secret', '%2fsecret', 'a?b', '.', '..', 'a\\b']:
            with self.subTest(value=value), self.assertRaises(ContractError):
                self.contract().prepare(path_parameters={'id': value}, body={'count': 1})

    def test_invalid_bodies_are_rejected(self):
        for body in [None, {'count': 0}, {'count': True}, {'count': 1, 'extra': 2}]:
            with self.subTest(body=body), self.assertRaises(ContractError):
                self.contract().prepare(path_parameters={'id': 'abc'}, body=body)

    def test_unknown_query_is_rejected(self):
        with self.assertRaises(ContractError):
            self.contract().prepare(path_parameters={'id': 'abc'},
                                    query={'endpoint': 'elsewhere'}, body={'count': 1})

    def test_external_reference_is_rejected_without_retrieval(self):
        with self.assertRaises(ContractError):
            OperationContract({'paths': {}, 'definitions': {
                'Input': {'$ref': 'https://example.com/schema'}}}, 'GET', '/x')

    def test_oas_nullable_local_reference(self):
        contract = OperationContract({'openapi': '3.0.3', 'components': {'schemas': {
            'Input': {'type': 'object', 'properties': {
                'label': {'type': 'string', 'nullable': True}}}}},
            'paths': {'/x': {'post': {'requestBody': {'required': True,
                'content': {'application/json': {'schema': {
                    '$ref': '#/components/schemas/Input'}}}}}}}}, 'POST', '/x')
        self.assertEqual(contract.prepare(body={'label': None}).body, {'label': None})

    def test_header_injection_and_control_characters(self):
        contract = OperationContract({'swagger': '2.0', 'paths': {'/x': {'get': {
            'parameters': [{'in': 'header', 'name': 'X-Scope', 'type': 'string',
                            'required': True}]}}}}, 'GET', '/x')
        self.assertEqual(contract.prepare(headers={'X-Scope': '42'}).headers,
                         (('X-Scope', '42'),))
        self.assertEqual(contract.prepare(injected_headers=['X-Scope']).headers, ())
        for headers in [{'X-Scope': 'a\r\nb'}, {'Other': 'a'}]:
            with self.assertRaises(ContractError):
                contract.prepare(headers=headers)
        with self.assertRaises(ContractError):
            contract.prepare(headers={'X-Scope': '42'}, injected_headers=['X-Scope'])

    def test_response_contract_and_local_references(self):
        contract = OperationContract({'swagger': '2.0', 'definitions': {
            'Result': {'type': 'object', 'required': ['id'], 'properties': {
                'id': {'type': 'integer'}}}}, 'paths': {'/x': {'get': {'responses': {
                    '200': {'schema': {'$ref': '#/definitions/Result'}}}}}}}, 'GET', '/x')
        self.assertEqual(contract.validate_response({'id': 1}), {'id': 1})
        with self.assertRaises(ContractError):
            contract.validate_response({'id': 'wrong'}, status=200)

    def test_unpinned_json_response_media_uses_sole_pinned_json_schema(self):
        # 1 Nov 2026 live defect: Amazon's Ads API answers some
        # vendor-versioned operations with plain application/json even
        # though the vendor media was requested. The body must still be
        # validated in full against the pinned schema; only the wire
        # media label is tolerated, and only when the pinned contract
        # names exactly one JSON schema.
        contract = OperationContract({'openapi': '3.0.3', 'paths': {'/x': {
            'get': {'responses': {'200': {'content': {
                'application/vnd.thing.v1+json': {'schema': {
                    'type': 'object', 'required': ['id'],
                    'properties': {'id': {'type': 'integer'}}}}}}}}}}}, 'GET', '/x')
        self.assertEqual(contract.validate_response(
            {'id': 1}, status=200, content_type='application/json'), {'id': 1})
        self.assertEqual(contract.validate_response(
            {'id': 1}, status=200, content_type='application/json; charset=utf-8'), {'id': 1})
        self.assertEqual(contract.validate_response(
            {'id': 1}, status=200, content_type='application/vnd.thing.v1+json'), {'id': 1})
        with self.assertRaises(ContractError):
            contract.validate_response(
                {'id': 'wrong'}, status=200, content_type='application/json')
        with self.assertRaises(ContractError):
            contract.validate_response(
                {'id': 1}, status=200, content_type='text/html')

    def test_unpinned_json_media_stays_fail_closed_for_ambiguous_contract(self):
        contract = OperationContract({'openapi': '3.0.3', 'paths': {'/x': {
            'get': {'responses': {'200': {'content': {
                'application/vnd.a.v1+json': {'schema': {
                    'type': 'object', 'required': ['a'],
                    'properties': {'a': {'type': 'integer'}}}},
                'application/vnd.b.v1+json': {'schema': {
                    'type': 'object', 'required': ['b'],
                    'properties': {'b': {'type': 'integer'}}}}}}}}}}}, 'GET', '/x')
        with self.assertRaises(ContractError):
            contract.validate_response(
                {'a': 1}, status=200, content_type='application/json')
        with self.assertRaises(ContractError):
            contract.validate_response({'a': 1}, status=200, content_type=None)
        self.assertEqual(contract.validate_response(
            {'a': 1}, status=200, content_type='application/vnd.a.v1+json'), {'a': 1})

    def test_sp_campaign_list_accepts_plain_json_response(self):
        # Real pinned contract for the 1 Nov 2026 live failure: POST
        # /sp/campaigns/list through the family tool was rejected with
        # family_response_contract_mismatch while the same endpoint
        # succeeded through advertising_data, which ignores the wire
        # media type. A realistic paused-campaign body must validate
        # when Amazon answers with plain application/json.
        from seller_backend.contract_catalog import contract
        entry = {'document_id': 'ads-48d68a32e6716d5672f566bf39d6a597f49a91813b154ae28018bd808feef6cb',
                 'group': 'ads_api_sponsored_products', 'key': 'POST /sp/campaigns/list',
                 'method': 'POST', 'model': 'SponsoredProducts_prod_3p',
                 'operation': 'ListSponsoredProductsCampaigns', 'path': '/sp/campaigns/list',
                 'provider': 'ads'}
        body = {'campaigns': [{'campaignId': '123456789012345', 'name': 'DE paused campaign',
                               'state': 'PAUSED', 'targetingType': 'MANUAL',
                               'startDate': '2025-03-14',
                               'budget': {'budget': 10.0, 'budgetType': 'DAILY'}}],
                'totalResults': 1}
        self.assertEqual(contract(entry).validate_response(
            body, status=200, content_type='application/json'), body)

    def test_unsupported_query_serialization_fails_closed(self):
        for extra in [{'style': 'deepObject'}, {'allowReserved': True}]:
            contract = OperationContract({'openapi': '3.0.3', 'paths': {'/x': {
                'get': {'parameters': [{'name': 'q', 'in': 'query',
                    'schema': {'type': 'string'}, **extra}]}}}}, 'GET', '/x')
            with self.assertRaises(ContractError):
                contract.prepare(query={'q': 'a'})

    def test_request_bounds_and_non_string_keys(self):
        for query in [{1: 'a'}, {'q': 'a' * 1_000_001}]:
            with self.assertRaises(ContractError):
                self.contract().prepare(path_parameters={'id': 'a'}, query=query,
                                        body={'count': 1})
