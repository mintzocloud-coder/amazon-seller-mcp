"""Regression tests for the A+ getContentDocument response contract.

Live evidence (5 Nov 2026, Check 76): Amazon returned HTTP 200 for
getContentDocument, but the gateway rejected the response with
``family_response_contract_mismatch``. The server log showed the
validation failing at
``contentRecord.contentDocument.contentModuleList.0.brandStoryAbout``
with validator ``type`` -- Amazon sends explicit ``null`` values for
inactive module slots in a content document, while the pinned official
model declares every module property as an object.

Fix: the runtime A+ document marks all 39 ContentModule module
properties ``x-nullable`` (the existing _normalize machinery turns
that into anyOf [object, null]). The official reference model under
docs/references/ is untouched; only the runtime pinned copy in
contract_data/ carries the patch, following the existing PageToken
type-widening precedent in the same document.

These tests pin the fix: null module slots validate, a fully valid
module validates, and the relaxation does NOT extend to non-module
fields or to non-null wrong types.
"""

import unittest

from seller_backend import contract_catalog
from seller_backend.contracts import ContractError


def _document(modules, name="Test Doc"):
    return {
        "contentRecord": {
            "contentReferenceKey": "test-key",
            "contentDocument": {
                "name": name,
                "contentType": "EBC",
                "locale": "en-US",
                "contentModuleList": modules,
            },
        }
    }


_VALID_TEXT_MODULE = {
    "contentModuleType": "STANDARD_TEXT",
    "standardText": {"body": {"textList": [{"value": "Body text"}]}},
}


class GetContentDocumentResponseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        entry = contract_catalog.get(
            "seller_api_aplus_content",
            "GET /aplus/2020-11-01/contentDocuments/{contentReferenceKey}",
        )
        cls.contract = contract_catalog.contract(entry)

    def _validate(self, payload):
        self.contract.validate_response(
            payload, status=200, content_type="application/json"
        )

    def test_valid_module_passes(self):
        self._validate(_document([dict(_VALID_TEXT_MODULE)]))

    def test_null_module_slots_pass(self):
        # The live Check 76 failure shape: inactive module slots arrive
        # as explicit nulls alongside the active module.
        module = dict(_VALID_TEXT_MODULE)
        module.update(
            {
                "brandStoryAbout": None,
                "premiumText": None,
                "standardCompanyLogo": None,
            }
        )
        self._validate(_document([module]))

    def test_null_module_slot_alone_passes(self):
        # A module whose only module property is null is still a
        # well-formed response under the patched contract.
        self._validate(
            _document(
                [{"contentModuleType": "BRAND_STORY_ABOUT", "brandStoryAbout": None}]
            )
        )

    def test_non_module_null_still_rejected(self):
        with self.assertRaises(ContractError):
            self._validate(_document([dict(_VALID_TEXT_MODULE)], name=None))

    def test_wrong_type_module_slot_still_rejected(self):
        module = dict(_VALID_TEXT_MODULE)
        module["brandStoryAbout"] = "not-an-object"
        with self.assertRaises(ContractError):
            self._validate(_document([module]))


if __name__ == "__main__":
    unittest.main()
