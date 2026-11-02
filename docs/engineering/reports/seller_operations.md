# Seller operations implementation report

25 October 2026. Local implementation and fixture verification completed; live Amazon acceptance is blocked on credentials, approved roles, actual regional seller connections, and verified report storage hostnames.

## Changed files

- `seller_backend/seller_ops.py`: ten strict Seller read/estimate adapters; current Orders 2026 endpoints; exact quota descriptors; verified report-type restriction catalog; metadata binding and RDT hook; bounded isolated report downloader.
- `tests/test_seller_ops.py`: 28 tests covering real adapter validation, HTTPX streaming boundaries, production Gateway/Store/Amazon credential and RDT integration using fixture HTTP.
- `docs/SELLER_API_COVERAGE.md`: exact paths, versions, default quotas, roles, fields, supported report types, constraints, primary sources, and genuine gaps.
- This report.

Only these assigned files were edited. Parent-owned Gateway/app wiring was reviewed and exercised, not edited by this agent. No requirements additions, secrets, external writes, live API calls, or deployment were needed.

## Integration interfaces

Constructor:

```python
SellerOperations(
    gateway, *, download_hosts=(), transport=None,
    max_wire_bytes=2 * 1024 * 1024,
    max_decoded_bytes=8 * 1024 * 1024,
    max_compression_ratio=100,
    download_timeout_seconds=30,
)
```

`transport` is an optional HTTPX transport boundary, not an authenticated client. Production uses the ordinary TLS-verifying client. `download_hosts` is a bounded sequence of exact lowercase supported AWS S3/CloudFront hostnames. Empty disables download. Deadlines must be positive and at most 120 seconds; byte/ratio limits have hard constructor ceilings.

All public methods are async and accept `(subject, payload)`:

```text
search_orders, get_order, search_catalog, get_catalog_item,
get_item_offers, estimate_fees, list_reports, get_report,
get_report_document, download_report
```

Every payload requires `region` and `marketplace_id`; method-specific fields are listed in the coverage document. The current app exposes these through `seller_data(operation: str, payload: dict)` and the Gateway creates `self.seller` using `config.report_download_hosts` and its fixture transport. Runtime environment key: `REPORT_DOWNLOAD_HOSTS`.

Dependencies consumed:

```python
await gateway.ensure_market(subject, region, marketplace_id)
await gateway.request(subject, 'seller', region, method, path, **kwargs)
await gateway.request_restricted(subject, region, 'GET', document_path,
                                 params={'enableContentEncodingUrlHeader': 'false'})
```

The last hook is used only when the authenticated report metadata identifies a registered restricted report type. Its absence fails closed. Parent Gateway now implements it using the Tokens API with one exact restricted resource path and uses the returned RDT only on the SP-API request. Plain report document requests use the ordinary seller access token. Report URL/document IDs/types cannot be supplied separately by tool callers.

`operation_descriptor(method, path)` returns a fresh `{'operation': name, 'rate': rate, 'burst': burst}` dictionary for verified routes or `None`; Gateway integrates it before rejecting unknown operations. `OPERATIONS` is the immutable descriptor tuple; `REPORT_TYPES` is the report policy registry mapping names to `restricted`, `roles`, and `regions`. These helpers do not authorize callers independently. Gateway/Store continue deriving company identity and credentials from `subject`.

`get_report_document` returns metadata without signed URL. `download_report` re-fetches report and document metadata, verifies ID/type/market/readiness, and returns bounded content in memory as UTF-8 (BOM handled) or base64, with content type, byte count, identifiers, and compression metadata.

## Verification

Initial tests were written and run before module creation; they failed with `ModuleNotFoundError: seller_backend.seller_ops`. The implementation then passed its initial adapter suite. A later read-only review reproduced numeric loopback aliases accepted by the first allowlist implementation and identified a missing total download deadline and malformed dict/enum/provider-object exceptions. Parent authorized repairs; all were fixed with regression coverage.

Final command:

```bash
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_seller_ops.py -v
```

Result: **28 tests passed**, including two tests using actual `Gateway`, `Store`, encrypted credentials, SQLite quotas, `Amazon`, and HTTPX fixture HTTP. They prove a restricted report requests exactly its specific RDT resource, the document API receives the RDT, storage receives no auth/token/cookies, and a different company uses its own regional credential and fails against the other company's report ID. Streaming fixtures exercise raw-byte size limits, GZIP truncation/concatenation/bombs, redirects, malformed URLs, private numeric aliases, empty host config, total timeout, and sanitized transport failure. Request tests cover current Orders filters, catalog exclusivity, nonfinite fee amounts, marketplace checks, and unknown fields/types.

Additional unchanged baseline integration command:

```bash
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_gateway.py -v
```

Result: **5 tests passed**. This validates existing Gateway regression behavior, not live Amazon. Parent owns full-suite verification during concurrent integration.

## Sources

Primary sources were browsed directly, and official current Orders, Catalog, Fees, and Reports OpenAPI models were inspected. The current Orders model and Amazon reference both identify version **2026-01-01**, not legacy Orders v0. Source URLs and operation/role evidence are enumerated in `docs/SELLER_API_COVERAGE.md`. No third-party endpoint/quota claims were used to implement adapters.

## Risks and exact blockers

- No live seller credentials/consent, app-role eligibility, or real provider responses were supplied. Local fixtures do not prove Amazon permissions, restricted-data approval, throttling behavior, regional availability, or production hostnames.
- Downloads default disabled until operators set verified exact S3/CloudFront hosts. Legitimate unrecognized host formats remain blocked. AWS-owned hostname restriction plus TLS avoids arbitrary operator-configured DNS names; deployment still requires trusted DNS/TLS/egress.
- Full Seller Central parity is not claimed. Unsupported API families/parameters and unavailable report types are explicitly listed in the coverage document. Non-`DONE` report diagnostic documents are excluded.
- Responses from catalog/pricing/fees are provider JSON after strict request validation; generated comprehensive provider response-schema validation is not implemented.
- Quotas use documented defaults, not dynamic limit-header adjustment. Fee estimates are not guaranteed actual fees.
- Returned report content can be sensitive. This module writes nothing to disk and excludes signed URLs; deployment/callers must preserve authorized handling, retention, encryption, and safe logging.
- The RDT helper's token exchange is parent-owned and requires restricted-role approval. It does not create a blanket report PII permission or make unknown report classifications safe.
