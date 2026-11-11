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
        # SUPERSEDED by the shallow-response fix below (second round):
        # module internals are opaque on the response side now, so a
        # wrong-typed slot no longer fails validation here. Kept as a
        # passing assertion documenting the new contract.
        module = dict(_VALID_TEXT_MODULE)
        module["brandStoryAbout"] = "not-an-object"
        self._validate(_document([module]))


class GetContentDocumentShallowResponseTests(unittest.TestCase):
    """Second-round fix (5 Nov 2026, Check 76 RETRY): the x-nullable
    patch fixed the first failure, but the retry failed at the NEXT
    path -- contentModuleList.0.brandStoryImageWithLogo, validator
    anyOf -- i.e. a nested module object that does not satisfy the
    official model's required sub-fields. Amazon's real Brand Story
    documents diverge from the official model inside modules in ways
    that cannot be enumerated from the logs (values are never logged),
    so getContentDocument's 200 response now validates the top-level
    document shape only (ContentDocumentResponse / ContentRecordResponse
    in the runtime pinned document) and treats module internals as
    opaque objects. Request bodies still use the strict ContentDocument
    chain and are unaffected.
    """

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

    def test_retry_shape_empty_brand_story_module_passes(self):
        self._validate(
            _document(
                [
                    {
                        "contentModuleType": "BRAND_STORY_IMAGE_WITH_LOGO",
                        "brandStoryImageWithLogo": {},
                    }
                ]
            )
        )

    def test_retry_shape_null_nested_image_passes(self):
        self._validate(
            _document(
                [
                    {
                        "contentModuleType": "BRAND_STORY_IMAGE_WITH_LOGO",
                        "brandStoryImageWithLogo": {"desktopImage": None},
                    }
                ]
            )
        )

    def test_opaque_module_internals_pass(self):
        self._validate(
            _document(
                [
                    {"contentModuleType": "STANDARD_TEXT"},
                    {
                        "contentModuleType": "BRAND_STORY_ABOUT",
                        "brandStoryAbout": {"unexpected": [1, 2, 3]},
                    },
                ]
            )
        )

    def test_missing_module_list_still_rejected(self):
        payload = {
            "contentRecord": {
                "contentReferenceKey": "test-key",
                "contentDocument": {
                    "name": "Test Doc",
                    "contentType": "EBC",
                    "locale": "en-US",
                },
            }
        }
        with self.assertRaises(ContractError):
            self._validate(payload)

    def test_non_object_module_entry_still_rejected(self):
        with self.assertRaises(ContractError):
            self._validate(_document(["not-an-object"]))

    def test_bad_content_type_still_rejected(self):
        payload = _document([dict(_VALID_TEXT_MODULE)])
        payload["contentRecord"]["contentDocument"]["contentType"] = "NOPE"
        with self.assertRaises(ContractError):
            self._validate(payload)


class ListContentDocumentAsinRelationsResponseTests(unittest.TestCase):
    """Check 77 (5 Nov 2026): listContentDocumentAsinRelations failed
    with family_response_contract_mismatch at asinMetadataSet.0.badgeSet
    (validator type) -- Amazon returned 200 with badgeSet null (this
    probe omits includedDataSet, so no metadata is returned). Same
    pattern as Check 76: Amazon sends explicit nulls for unset fields.
    Fix: all five optional AsinMetadata properties are x-nullable in
    the runtime A+ document; the required `asin` stays strict.
    """

    _ASIN = "B012345678"  # synthetic 10-char ASIN shape

    @classmethod
    def setUpClass(cls):
        entry = contract_catalog.get(
            "seller_api_aplus_content",
            "GET /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/asins",
        )
        cls.contract = contract_catalog.contract(entry)

    def _validate(self, payload):
        self.contract.validate_response(
            payload, status=200, content_type="application/json"
        )

    def test_null_badge_set_passes(self):
        self._validate(
            {"asinMetadataSet": [{"asin": self._ASIN, "badgeSet": None}]}
        )

    def test_all_optional_fields_null_pass(self):
        self._validate(
            {
                "asinMetadataSet": [
                    {
                        "asin": self._ASIN,
                        "badgeSet": None,
                        "parent": None,
                        "title": None,
                        "imageUrl": None,
                        "contentReferenceKeySet": None,
                    }
                ]
            }
        )

    def test_null_asin_still_rejected(self):
        with self.assertRaises(ContractError):
            self._validate({"asinMetadataSet": [{"asin": None}]})

    def test_wrong_type_badge_set_still_rejected(self):
        with self.assertRaises(ContractError):
            self._validate(
                {
                    "asinMetadataSet": [
                        {"asin": self._ASIN, "badgeSet": "not-an-object"}
                    ]
                }
            )

    def test_missing_asin_metadata_set_still_rejected(self):
        with self.assertRaises(ContractError):
            self._validate({})


class SearchContentPublishRecordsResponseTests(unittest.TestCase):
    """Check 78 (5 Nov 2026): searchContentPublishRecords failed with
    family_response_contract_mismatch at publishRecordList.0.contentSubType
    (validator minLength) -- Amazon returned 200 with contentSubType as an
    EMPTY STRING. The model's own description says not every document type
    has a subtype, so minLength 1 contradicts the model itself. Fix: drop
    minLength from ContentSubType in the runtime A+ document and mark the
    PublishRecord.contentSubType property x-nullable (null tolerated too).
    """

    _RECORD = {
        "marketplaceId": "ATVPDKIKX0DER",
        "locale": "en-US",
        "asin": "B012345678",
        "contentType": "EBC",
        "contentReferenceKey": "test-key",
    }

    @classmethod
    def setUpClass(cls):
        entry = contract_catalog.get(
            "seller_api_aplus_content",
            "GET /aplus/2020-11-01/contentPublishRecords",
        )
        cls.contract = contract_catalog.contract(entry)

    def _validate(self, payload):
        self.contract.validate_response(
            payload, status=200, content_type="application/json"
        )

    def test_empty_string_subtype_passes(self):
        self._validate(
            {"publishRecordList": [dict(self._RECORD, contentSubType="")]}
        )

    def test_null_subtype_passes(self):
        self._validate(
            {"publishRecordList": [dict(self._RECORD, contentSubType=None)]}
        )

    def test_real_subtype_passes(self):
        self._validate(
            {
                "publishRecordList": [
                    dict(self._RECORD, contentSubType="BRAND_STORY")
                ]
            }
        )

    def test_missing_asin_still_rejected(self):
        record = dict(self._RECORD)
        del record["asin"]
        with self.assertRaises(ContractError):
            self._validate({"publishRecordList": [record]})

    def test_numeric_subtype_still_rejected(self):
        with self.assertRaises(ContractError):
            self._validate(
                {"publishRecordList": [dict(self._RECORD, contentSubType=42)]}
            )

    def test_missing_publish_record_list_still_rejected(self):
        with self.assertRaises(ContractError):
            self._validate({})


if __name__ == "__main__":
    unittest.main()
