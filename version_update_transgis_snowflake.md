# Antigravity handoff — TransGIS Snowflake pilot

Base `fe60c2b0bd7b81c3d897df5394b7b6caee41f240` (matches confirmed local main). Apply the supplied patch to a **new feature branch** `feature/transgis-snowflake-pilot`; preserve unrelated files and historical research. The original PostGIS database was unavailable, so the new real public snapshots are not claimed to be the original canonical data. The pipeline is a new source-level geospatial candidate pilot, not a deployed replacement for the existing agent.

Verified on Linux: corrected missing pyproj dependency and the ingestion-recovery test's implicit SQLite transaction. Original backend 50 passed, 3 live tests skipped; seven new offline tests verify actual source, hash, bounds, query/refusal, real 80-query gate, and actual Snowflake export. Two real files staged into Snowflake and reingested with FORCE; exact 834 feature hashes, 1,760 observations, 463 H3 values, and 638 pair IDs matched; maximum distance difference 0.314141 m. Zero conflicts. Dedicated X-Small warehouse suspended. No Cortex service, native app, actual LLM benchmark, RBAC grants or sharing executed.

```powershell
git status --short
git switch main
git pull --ff-only origin main
git rev-parse HEAD
git switch -c feature/transgis-snowflake-pilot
git apply --check TransGIS-Snowflake-upgrade.patch
git apply TransGIS-Snowflake-upgrade.patch
git diff --check
python -m pip install -r backend/requirements.txt -r warehouse_snowflake/requirements.txt
Push-Location backend
python -m pytest -q
Pop-Location
python -m unittest discover -s warehouse_snowflake/tests -v
python -m warehouse_snowflake.pipeline --out runs/transgis-pilot
python -m warehouse_snowflake.evaluate --db runs/transgis-pilot/transgis.db --out runs/transgis-pilot/eval
python -m warehouse_snowflake.verify_export --export warehouse_snowflake/evidence/live/cloud_export.csv --counts warehouse_snowflake/evidence/live/validation_counts.csv
npm --prefix frontend ci
npm --prefix frontend run build
```

Expected 50 original pass/3 live skipped, 7 new tests, 80 actual deterministic question matches, 3,695 cloud export rows, max distance < 1 m. If Git main differs or there are unrelated edits, stop and inspect rather than overwrite. Verify no secrets/Python DB/cache/generated outputs in diff; stage source, public snapshots, documentation and pinned evidence only. Do not rerun cloud tests automatically (already verified with bounded warehouse). Review documentation `warehouse_snowflake/README.md` for explicit SnowPro Core coverage and optional pending labs. Once local tests pass, push feature branch, open PR and wait for green CI; do not direct-push main.
