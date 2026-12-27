# TransGIS Snowflake portfolio pilot

## Current verified state
The existing `main` at `fe60c2b0bd7b81c3d897df5394b7b6caee41f240` had a PostGIS schema but no running canonical DB. This upgrade keeps the existing API, UI, canonical research artifacts and historical simulation untouched. It captures a **new** versioned public-source dataset, uses geospatial candidate retrieval (not conflation), and validates a Snowflake warehouse against an independent projected-geospatial reference. Only official public source records are ingested. The 2014–2016 municipal ADT and FDOT 2025 AADT are separate measurement types; zeros are withheld rather than misinterpreted as actual counts. No historical identity matches are invented.

| Evidence | Observed result |
|---|---:|
| Real official records | 463 Gainesville stations + 371 Alachua FDOT segments = 834 |
| Measurement slots | 1,760; 435 observed, 1,325 unavailable |
| H3 resolution-9 station cells | 463 point IDs matched, 341 distinct cells |
| Spatial candidate IDs | 638 pairs, exact set parity; 391 stations with candidates |
| Distance comparison | max absolute difference 0.314141 m, < 1 m tolerance |
| Actual Snowflake exports | 3,695 rows verified; 834 source hashes + 1,760 observations + 463 H3 + 638 candidates |
| Duplicate raw ingestion | 1,668 feature / 3,520 observation landing rows; deduped typed views unchanged, zero conflicting IDs |
| Local evaluation | 80 actual deterministic SQLite queries matched gold from raw records (not LLM quality) |

Real source snapshot: [Gainesville open data](https://data.cityofgainesville.org/resource/v2qq-gus2.json) and [FDOT ArcGIS RCI layer 0](https://gis.fdot.gov/arcgis/rest/services/RCI_Layers/FeatureServer/0). Exact query, date, source row counts and SHA256 are in `data/manifest.json`. Archived copies are bounded public records, not refresh claims. Demo SQL executed on December 26, 2026 in `TG_PORTFOLIO_DEMO_DB.PILOT` and `TG_DEMO_WH`; the warehouse was explicitly observed suspended. See `evidence/live/` for executed SQL, counts, exported rows, verifier output and the shutdown observation. No new Cortex service or task was started.

## Run locally (no credentials)
From repo root, using Python 3.12:

```sh
python -m pip install -r warehouse_snowflake/requirements.txt
python -m warehouse_snowflake.pipeline --out runs/transgis-pilot
python -m warehouse_snowflake.evaluate --db runs/transgis-pilot/transgis.db --out runs/transgis-pilot/eval
python -m warehouse_snowflake.ask --db runs/transgis-pilot/transgis.db --question 'What is the ADT for Gainesville station 1000 in 2014?' --retrieve
python -m warehouse_snowflake.verify_export --export warehouse_snowflake/evidence/live/cloud_export.csv --counts warehouse_snowflake/evidence/live/validation_counts.csv
python -m unittest discover -s warehouse_snowflake/tests -v
```

Use a fresh output directory on each build. The FTS retrieval index contains descriptions and provenance, not numerical facts. The deterministic planner refuses unknown source IDs, unsupported metrics or ambiguous requests and only executes parameterized query templates. Candidate search uses an indexed local EPSG:6440 metre geometry and all exact geography pairs in Snowflake; different distance models do not imply mismatch if within the documented tolerance. No H3 filtering that can miss boundary pairs is applied. Candidate proximity is *not* a canonical identity association.

## SnowPro Core (COF-C03) practical coverage
Aligned to [Snowflake's official certification overview](https://learn.snowflake.com/en/certifications/snowpro-core-c03/) and [Core prep course](https://learn.snowflake.com/en/courses/OD-COREPREP/). This is a project-based study aid, not certification or exam completion.

| Core topic | Demonstration | Verification |
|---|---|---|
| Architecture / objects / warehouses | isolated DB, schema, X-Small virtual warehouse, typed views, independent storage and compute | live creation, queries, suspend observed |
| Loading / connectivity | internal stage, NDJSON COPY INTO, filename metadata, repeat forced ingestion; optional connector profile | live stage and COPY; Python connector script provided but unexecuted |
| Structured/semi-structured | raw VARIANT, typed metrics, GEOGRAPHY, H3 cells, SQL CTEs and window functions | full CSV parity |
| Data transformation / quality | unique source keys, SHA256, conflict quarantine views, missing value policy | live counts/conflict and parity proof |
| Performance / cost | exact geo join, H3 aggregation, query tag, bounded X-Small/timeout and auto-suspend | live spatial output and suspension; query history/caching/resource cost labs provided, not measured |
| Protection / lifecycle / sharing | one-day retention, secure public view, role grant template, clone/Time Travel, secure sharing and staged unload exercises | retention and secure view created; clone, Time Travel, extra RBAC, sharing and unload templates pending |
| Automated ingestion | Streams/triggered task audit template, initially suspended | SQL provided, not created/executed in live run |
| AI / applications | evidence retrieval, semantic view and Cortex Search optional lab; future Cortex Agent with allowlisted tools | local FTS and actual deterministic query tests; Cortex not deployed |

## Reproduce Snowflake safely
`sql/01_setup.sql` and `sql/02_load.sql` define the isolated warehouse and pipeline. See executed SQL under `evidence/live/` for the precise duplicate-load, CSV export and shutdown sequence. Upload generated two NDJSON files to the new stage via Snowsight, or install `snowflake-connector-python` separately and configure a named connection profile outside the project; call `python -m warehouse_snowflake.live --profile YOUR_PROFILE --folder runs/transgis-pilot --output runs/transgis-pilot/live.json --execute-cloud --load --duplicate` only with explicit permission for credits and after verifying the isolated namespace is new or belongs to this pilot. The `live.py` path has not been executed, while the Snowsight path has. No account-level role or share is automatically created. `sql/03_snowpro_labs.sql` provides optional labs; run individually and suspend the warehouse. `sql/04_cortex_opt_in.sql` is separately approved because search serving/refresh incurs charges; suspend both Cortex Search layers when finished. See official [geospatial functions](https://docs.snowflake.com/en/sql-reference/functions-geospatial), [Cortex Search](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-search/cortex-search-overview), [semantic views](https://docs.snowflake.com/en/user-guide/views-semantic/sql), and [Cortex Analyst REST API](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-analyst/rest-api).

## Next phase
When original PostGIS comes online, use a read-only canonical export and reconcile the complete associations with the frozen matcher and label sets (do not assume this new pilot's candidate-only pairs are the historical entities). Connect the existing API/UI via an explicit provider adapter and evaluate real logged Cortex/UF NaviGator model executions on independently reviewed natural-language questions. Never report the historical simulation as an actually executed agent benchmark. No full production multi-cloud or live agent deployment is claimed.
