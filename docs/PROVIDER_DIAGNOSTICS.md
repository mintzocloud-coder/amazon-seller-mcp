# Amazon report rejection diagnostics

HTTP rejections now retain an allowlisted `provider_diagnostics` object in failed
jobs: `http_status`, `provider_error_classification`, and an optional
`amazon_request_id`. Direct MCP tool failures and their logs include the same
sanitized metadata. Existing job codes, failure states and retry policy remain
unchanged; existing jobs are not rewritten or resubmitted.

Classification is derived from status: 403 is `access_denied`, 401 is
`authentication_failed`, and other non-retryable 4xx responses are
`request_rejected`. These are backend classifications, not Amazon error-body
codes, and do not establish a particular missing role or authorization cause.
429 and server/transport failures retain their existing safety behavior.

Only UUID-shaped `x-amzn-RequestId` values are retained; absent, malformed,
duplicate or other-format IDs are omitted. Error bodies are never read, and
tokens, raw bodies and header collections are never included in diagnostics.
An Amazon support investigation can correlate a retained request ID with the
upstream rejection. Do not infer a credential or role change from 403 alone.

The `request_report` local type/region guard now reports
`unsupported_report_type` and explicitly states that no report was submitted.
This is separate from an upstream HTTP rejection. The allowlist itself is
unchanged.

This change is based on live source `479bb340039ccabbf1cee12eb9e17286fa6d8c97`.
It does not deploy, change credentials or permissions, clear quarantined jobs,
or fix the upstream authorization condition itself.
