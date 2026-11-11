# Live source reconciliation (2026-11-11)

The deployed MCP source already exists on `master-task-dev` at
`d42bbba2ab192b8962fb782c93644df20e81e766`. This recovery branch descends from
that commit; it does not deploy the older `main` tree.

## Verified evidence

- Cloud Build: `93d092d4-f55c-4b53-8480-25645f0ae996`, `us-east4`, SUCCESS.
- Source bucket: `project-10b402f2-80b6-4e0a-930_cloudbuild`.
- Source object: `source/1793863159.227581-6dee8d4610364b238b9f6815b4198e15.tgz`.
- Source generation: `1793863164338122`.
- Archive SHA256: `361ecd361ec1afacaef929714258afdba69a0f77f84f0f844192a44ec8c464df`.
- Image digest: `sha256:b68fd0b655d77172e91847a6eab09be67c06e4fdc1eebeb997a491863bf09a53`.
- Observed MCP revision: `amazon-seller-mcp-00067-pc6`, 100% traffic.

The archive SHA256 equals Cloud Build's recorded source SHA256, and its
generation and output image digest match the build record. All 434 members
(367 regular files) passed pre-extraction path, type, duplicate-name, Windows
reserved-name, and bounded-size checks. No symlinks or special files were extracted.

Every non-cache archive file matches the above Git commit after CRLF/LF
normalization. Only `.gitignore` and `LICENSE` exist in Git but not the archive.
Compared with main `3e770a73d0964482807555dc7b19bbeaa25cdc06`, the live source
has six additional backend modules and 17 changed backend modules.

## Integrated change

The readiness implementation, documentation and regression tests from PR #2
head `ecf8dfcbebd55446de3eb28db0fc3041ad967c86` are applied to the live base.
The only runtime modification to existing live source is `automation_status`
in `seller_backend/app.py`; the new module performs SELECT-only aggregates.
CI uses pytest 8.4.2 and collects both unittest and pytest-style tests.
The live base already includes the PR's pyasn1 0.6.5 dependency fix and
PostgreSQL migration/primary-key expectations; those are preserved.

## Secret review and publication boundary

No archive, virtual environment, local cloud metadata, credentials, database,
pytest cache or bytecode is included in the recovery commit. `.env.example`
contains placeholders only. A targeted scan found no private keys, GitHub
tokens, Google API keys or Amazon refresh tokens. AWS-shaped strings examined
in the archived contract files are pre-existing API sandbox/example URLs.

An offline detect-secrets 1.5.0 scan reported 371 findings (hashes, encoded
API examples, test credentials and keyword matches). Every finding's line
already exists in the live Git base; none is introduced by the readiness diff.
This is not a claim that heuristic scanning proves the absence of all secrets.
No credential-shaped value was copied into this report or test output.
Git history filename review found no .env, PEM, P12, credentials.json or DB
artifact. Existing history is retained, with no history rewrite or force push.

## Release gate

This is a review branch, not a deployment. Merge/deployment must wait for the
combined branch's CI, PostgreSQL acceptance and review. Passing PR #2 alone
does not establish compatibility of the larger live source tree. Cloud Run
rollout and live seller/provider behavior remain untested by this change.
