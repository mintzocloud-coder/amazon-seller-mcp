# Amazon Seller mapping package

Start with IMPLEMENTATION_PLAN.md for the frozen 46-new-tool plan (59 existing; 105 planned total). This is a mapping checkpoint, not a new backend release. No new tools or implementation tests have been executed by this mapping phase.

- MASTER_SP_API_MAP.md / .json: all 329 old-audit rows and 342 current official non-vendor operation entries, with lineage and implementation status.
- IMPLEMENTATION_PLAN.md / .json: exact proposed family tools and per-operation implementation checklist.
- ads_contract_review.json: 216 SP/SB/SD/profiles/reporting entries, plus separately scoped unified-v1 sources.
- current_tools.json: 59 existing tools, 28 local orchestration and 31 provider-facing.
- model_review.md: missing/malformed audit routes, repaired matches and additional model entries.
- Raw family mappings preserve the original audit without silently rewriting it.
- references/: pinned official schema snapshots and provenance.

Implementation order is mapping → full selected implementation batch → combined tests → fixes/retests → live acceptance. Vendor, retired/unmatched, specialized approval and mixed-product unified Ads records are not silently treated as runnable seller operations. Current official schema presence is not evidence of deployment permissions.

Selected inventory: 558 operation entries (342 SP-API +216 Ads). Of these, 48 are explicitly outside the selected live rollout; 18 have implemented source coverage. The remaining 492 entries require new implementation or extension, including internal token handling. This is not a missing-tool count.
