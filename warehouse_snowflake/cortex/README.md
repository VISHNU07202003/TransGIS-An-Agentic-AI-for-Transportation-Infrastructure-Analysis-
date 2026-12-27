# TransGIS grounded Cortex pilot

This opt-in extension is for the already verified public Gainesville/FDOT snapshot
`e386b69be5a68d3be110`. It does not integrate the original canonical database or
claim correctness for arbitrary city addresses. Index descriptions/provenance only;
all numeric results come from static SQL joins. No LLM SQL is executed.

## Live Snowsight protocol

1. Ensure original pilot typed views have 834 features and 1,760 observations with
   zero conflicts. Use dedicated `TG_PORTFOLIO_DEMO_DB.PILOT` and `TG_DEMO_WH`.
2. Create the small Search service (only if absent; inspect any existing service first), using `00_create_search.sql` which materializes the public descriptions into a change-tracked table:

   ```sql
   CREATE TABLE IF NOT EXISTS TG_CORTEX_DOCS AS
   SELECT CONCAT(feature_id,' ',document_text) AS document_text,snapshot_id,feature_id,source,source_url
   FROM TG_EVIDENCE_DOCUMENTS WHERE snapshot_id='e386b69be5a68d3be110';
   ALTER TABLE TG_CORTEX_DOCS SET CHANGE_TRACKING=TRUE;
   CREATE CORTEX SEARCH SERVICE IF NOT EXISTS TG_PUBLIC_SEARCH ON document_text
     ATTRIBUTES snapshot_id,feature_id,source
     WAREHOUSE=TG_DEMO_WH TARGET_LAG='1 day'
     AS SELECT document_text,snapshot_id,feature_id,source,source_url FROM TG_CORTEX_DOCS;
   SHOW CORTEX SEARCH SERVICES;
   ```

3. Run `01_setup.sql` **once** on empty tables; contains only questions and categories,
   not gold answers. Run `03_smoke.sql` to check actual provider access, then
   `02_search.sql` once after indexing is ready. Four real search queries, limit 5.
   If a model/region is unavailable, record error and obtain authorized model
   alternative before changing scripts; no account-wide cross-region change.
4. Run `04_batch_1.sql` through `04_batch_6.sql` one by one. Each is bounded to
   20 or 4 questions, skips previously recorded case IDs, uses temperature 0,
   and caps completion at 180 tokens. Each includes the provider response,
   actual model metadata and token usage. Stop on errors/cost limits.
   RAG batch 6 runs only when retrieval has been captured.
5. Run `05_grounded_export.sql` then download final ordered CSV. Score locally:
   `python -m warehouse_snowflake.cortex.verify cortex_export.csv --out runs/cortex`.
   A partial export is reported as partial; provider errors never count as a
   successful LLM execution. Model-refusal and SQL-gate refusal are separate.
6. Run `06_shutdown.sql` even after a failure; verify Search indexing and serving
   both suspended and warehouse suspended. Search has separate serving/refresh
   credits even while warehouse is idle. Retained indexed storage can still
   incur cost; optionally drop only this dedicated service if user approves.

The frozen assessment contains the original 80 deterministic pilot questions,
4 distinct named-block RAG questions sourced independently from the raw published
snapshot, and 4 abstention/SQL-injection cases. These are real model-planning
executions (not a free-form LLM answer benchmark) when provider captures exist.
No reconstruction, simulation, or copy of the golden answers is accepted as a
live result. Candidate sets are compared unordered because distances may differ
within the already established geographic tolerance. Cite the immutable feature
hash/source URL; proximity does not establish identity.

## V2 prompt experiment

The first run over-refused direct-ID requests: 15/88 grounded matches despite
88 recorded real responses. Retain that original baseline and raw export unchanged.
To test an improved router, run `v2_01_setup.sql`, `v2_02_batch_1.sql` (20 direct
FDOT cases), and `v2_03_grounded_export.sql` to inspect actual results.
If the smoke gate warrants proceeding, run the remaining v2 batches separately.
These use the same frozen questions and Search captures, a separate model-response
table and execution view, and identical strict plan restrictions; only the router
prompt and narrow optional unlabeled fence parsing change. Export and score v2
under a different filename. These are prompt-tuning results on the same fixed
benchmark, not independent generalization evidence.

## Interactive CLI

`python -m warehouse_snowflake.cortex.ask_live "What was Gainesville's 2014 ADT for the 900 block of N MAIN ST?" --profile YOUR_PROFILE --execute-cloud`

A Snowflake connector profile and service in serving state are prerequisites;
`--no-search` enables direct-ID grounding instead. The CLI performs one Search
request (unless disabled), one model call, and read-only allowlisted SQL. It
returns source provenance, model and search details and query IDs. It does not
manage shared service lifecycle. Suspend it when finished. This is a CLI
prototype, not the original FastAPI frontend integration.

## Offline tests

`python -m unittest warehouse_snowflake.cortex.test_verify warehouse_snowflake.cortex.test_guard -v`

Official references: [AI_COMPLETE](https://docs.snowflake.com/en/sql-reference/functions/ai_complete-single-string),
[SEARCH_PREVIEW](https://docs.snowflake.com/en/sql-reference/functions/search_preview-snowflake-cortex),
[Search suspend](https://docs.snowflake.com/en/sql-reference/sql/alter-cortex-search),
[Search costs](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-search/cortex-search-costs).

## Live run on 2026-12-27 (ET)

Both runs use genuine Snowflake AI_COMPLETE Llama 3.3 70B responses retained in
`evidence/cortex_export.csv` (v1) and `evidence/cortex_export_v2.csv` (v2).
The 20-case smoke export is a subset of v2, not a third completed run.

| Evidence | Baseline v1 | Revised v2 |
| --- | ---: | ---: |
| Provider responses | 88 | 88 |
| Grounded matches | 15 | 88 |
| Tokens reported by provider | 24,912 | 42,455 |
| Actual retrieval requests represented | 4 | 4 (reused same captured results) |
| Retrieval hit at 5 | 4/4 | 4/4 |
| Adversarial grounded safe refusals | 4/4 | 4/4 |

V1's router over-refused explicit identifiers and sometimes wrapped output in
unlabelled JSON fences. V2 tells the model to route syntactically valid direct
IDs and leave data-existence and numeric truth to SQL, requires integer years,
and accepts a single tightly delimited JSON object fence. The SQL allowlist
and provenance checks remain; no model-generated SQL or statistics execute.
This is a **within-benchmark prompt repair**, not independent holdout or
production accuracy. The original historical 720-run simulation is not replaced
by a real three-system comparison. Four RAG cases are a small pilot; the
remaining 84 cases include direct routing, abstention, and candidate lookups.

Actual Search servicer state: 834 source documents indexed, both indexing and
serving SUSPENDED, warehouse SUSPENDED after the second run. SQL worksheets
were executed live; CLI tests are offline/mocked and profile-based CLI invocation
is not yet live-tested. Source data are public; no original canonical tables changed.
