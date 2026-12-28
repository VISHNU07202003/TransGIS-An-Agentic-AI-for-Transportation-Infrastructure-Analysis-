# TransGIS Phase 3 — Antigravity handover

Base: `main` at `a6851d449a2aae4d9d9efbddfcd0560fb23573e9` (Phase 2 merged).
Recommended branch: `feature/transgis-integrated-cortex-holdout-v3`.
Do not replace the original directory or merge directly into main.

## What changed

- FastAPI and React now expose an explicitly enabled Snowflake snapshot chat
  provider; default GIS unchanged. Historical source IDs only; no mapping
  a selected map/intersection ID into a Snowflake record. Typed plan checks
  before parameterized SQL, pinned source, provenance URL/hash, no SQL from
  model, strict error/refusal, no fallback.
- Required analyst bearer token, server-only profile, durable 2/minute and
  20/day request defaults, one concurrent call/process, timeouts, no retries.
- Frozen 24-question holdout, raw-source, normalized SQL and Cortex Search
  compared using the same frozen model and guide. 72 actual model calls,
  24/24 each, 21/21 provenance each, 3/3 retrieval hits each; 34,995 reported
  tokens total. Local deterministic A/B 13/24 each. Same snapshot, new primary
  feature IDs/wording. No accuracy uplift for Cortex, no 720 historical
  simulation replacement or production generalization claim.
- Actual raw cloud CSVs, six successful query batch identities, local scoring,
  preflight and shutdown evidence retained. All Search states/warehouse
  suspended. Per-case model latency and cost unmeasured.

## Apply and verify

From the checked-out TransGIS project directory, ensure a clean working tree:

```powershell
git switch main
git pull --ff-only
git switch -c feature/transgis-integrated-cortex-holdout-v3
git apply --check TransGIS-Phase3-upgrade.patch
git apply TransGIS-Phase3-upgrade.patch
git diff --check
```

The patch is generated from the exact Phase 2 merged base. Downloads
placed elsewhere should be referenced by their full path. Don't stage ZIPs,
patch downloads, generated runs or credentials.

Run the tests with the existing Python environment:

```powershell
python -m pip install -r backend/requirements.txt
python -m pip install -r warehouse_snowflake/requirements.txt
cd backend
python -m pytest -q
cd ..
python -m unittest discover -s warehouse_snowflake/tests -v
python -m unittest warehouse_snowflake.cortex.test_verify warehouse_snowflake.cortex.test_guard warehouse_snowflake.cortex.test_pinned warehouse_snowflake.labs.test_verify -v
python -m unittest eval.holdout.test_holdout eval.holdout.test_live_evidence -v
npm --prefix frontend ci
npm --prefix frontend run build
git diff --check
```

Refer to `backend/SNOWFLAKE_SNAPSHOT.md` for app configuration and
reproducible DOM/HTTP fixture smoke. Do not run live cloud calls without a
server-only Snowflake connector profile and authorized credits. Existing
live cloud worksheet verification is separate from actual connector-profile
app verification. The local smoke mocks the model, SQL, Search and map.

After all tests and secret review, stage only intended source, test, docs
and evidence files, commit, push the feature branch, open a PR and wait
for green CI before merge. Keep prior benchmarks unchanged.

## Verified results before handoff

- Backend: 76 passed, 3 live-provider checks skipped.
- Warehouse pilot: 7 passed. Existing Cortex/labs: 17 passed.
- Holdout: 8 passed, including offline replay of the actual 72-response CSV
  and shutdown/query-history checks. **108 offline tests passed total.**
- React TypeScript/Vite build: passed; large bundle warning retained.
- React DOM + FastAPI real localhost HTTP fixture smoke: passed.
- Live Snowflake worksheet comparison, raw export and final suspended states:
  verified. No actual live application connector, Docker image, or installed
  full browser UI test claimed.
