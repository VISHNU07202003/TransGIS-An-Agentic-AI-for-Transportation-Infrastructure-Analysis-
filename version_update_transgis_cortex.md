# TransGIS phase 2 — Cortex and SnowPro verification

Base: GitHub main merge 3f0f911088ccb3042329ddca79c6ca86307038c3 (TransGIS PR #1).
Apply only onto this base or review conflicts. Preserve original project and v1 pilot.

## What is implemented
* Real Snowflake Cortex Search service over a materialized 834-document public description snapshot; four named-block queries with actual request IDs; retrieval is evidence only.
* Typed Llama 3.3 70B planning with JSON validation; model-generated numeric answers or arbitrary SQL execution is not allowed. Static SQL selects observation, provenance or candidate rows; missing data and unsafe requests return unavailable.
* Two real 88-question benchmark runs, stored separately. V1: 15/88 due primarily to over-refusal. V2: 88/88 on the SAME benchmark after prompt iteration and narrowly parsing a single JSON fence. 176 completed provider calls; no independent holdout generalization claimed. Four RAG queries were run once and reused in both evaluations.
* RBAC secure-view positive and denied-base-table negative proof; restore from Time Travel and zero-copy clone; 2-event CDC manually executed task, successful and consumed; query history and warehouse metering captured; per-query credit attribution pending.
* Both indexing and serving suspended; final demo warehouse suspended. Temporary role revoked/dropped; lab task and stream removed. No existing MarketTrace or canonical GIS data altered.

## Antigravity steps
1. Ensure clean checkout, fetch main (use host terminal TLS verification if needed). Create `feature/transgis-cortex-snowpro-v2`.
2. Apply the patch with `git apply --check TransGIS-Cortex-SnowPro-upgrade.patch`, then `git apply`.
3. From repo root run:
   ```sh
   python -m pip install -r warehouse_snowflake/requirements.txt
   python -m unittest discover -s warehouse_snowflake/tests -v
   python -m unittest warehouse_snowflake.cortex.test_verify warehouse_snowflake.cortex.test_guard warehouse_snowflake.cortex.test_pinned warehouse_snowflake.labs.test_verify -v
   python -m warehouse_snowflake.cortex.verify warehouse_snowflake/cortex/evidence/cortex_export.csv --out runs/cortex-v1
   python -m warehouse_snowflake.cortex.verify warehouse_snowflake/cortex/evidence/cortex_export_v2.csv --out runs/cortex-v2
   python -m warehouse_snowflake.labs.verify
   ```
4. Run backend pytest and frontend Vite build; inspect `git diff --check`, exclude local outputs, cache and ZIP/patch, review no secrets. Push feature branch and open PR; wait for CI and review before merge.
5. Do NOT rerun cloud setup by default. The live evidence is pinned. If re-running, use fresh objects, explicit credit budget and suspend afterward. No credentials in repository.
6. Next: integrate the verified router as a provider in original FastAPI UI; implement meaningful independent held-out and actual A/B/C comparisons; no simulated results portrayed as empirical.

## Verified locally after implementation
50 backend tests pass (3 live-provider tests skipped; local proxy environment unset for mocked HTTP tests), 7 foundation pilot tests pass, 17 Cortex/lab tests pass, frontend Vite build passes. Total 74 offline tests. Windows and GitHub phase-2 CI still need to run on the new PR.
