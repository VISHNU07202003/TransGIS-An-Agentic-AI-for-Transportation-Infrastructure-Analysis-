# Phase 3 frozen holdout: public-source A/B/C

This is a new controlled benchmark on the pinned public pilot snapshot
`e386b69be5a68d3be110`. It does **not** replace the old historical simulated
720-run A/B/C with measured results, and it is not the original canonical
PostGIS layer. No production/generalization claim follows from it.

## Frozen before inference

- 24 cases with primary IDs disjoint from the prior 88 tuned cases, unique
  named blocks, explicit and paraphrased requests, missing observations,
  provenance, nonempty and empty spatial candidates, and three abstention
  requests.
- Gold derived from preserved source JSON, not from earlier model answers or
  Snowflake export. For proximity, brute-force all raw line geometries per
  station in EPSG:6440, excluding cases within 1m of the 100m boundary to
  tolerate the declared projected-vs-spherical distance difference.
- All legitimate answers require source URL and payload SHA-256 (as well as
  typed values, field and units where relevant). Missing values must remain
  unavailable. Candidate sets require exact unordered IDs and the
  candidate-not-entity-match warning. Unsupported requests require
  UNAVAILABLE. No guessed traffic numbers.
- `manifest.json` pins source manifest, previous gold, new gold, unchanged
  V2 guide SHA-256 and main archive commit. The source files' full SHA-256
  checks are also enforced. This is an **unseen primary-ID and wording split
  on one snapshot**, not independent data distribution, external expert
  review, or proof of geographic/temporal generalization. Do not regenerate
  exam questions or change model/guide based on holdout scores.

## Actual deterministic offline comparison

Run from repository root with Python 3.12 and dependencies in
`warehouse_snowflake/requirements.txt`:

```sh
python -m eval.holdout.run --out runs/holdout-local-001
python -m unittest eval.holdout.test_holdout -v
```

A_RAW scans the original raw public source JSON directly; B_NORMALIZED
executes normalized SQLite queries against an actual built pilot. Both use
the existing strict deterministic planner, so this isolates data-access
behavior for supported wording without changing the old planner; neither
uses LLMs or lexical retrieval. C_CORTEX remains explicitly blocked in
this mode. The held-out cohort is intentionally more challenging than the
prior deterministic 80; the two baselines each actually executed 24 queries
and matched 13/24, with misses concentrated in supported meaning expressed
as different wording/named blocks. These are **not LLM results**.
`evidence/local_summary.json` and `evidence/local_results.json` are captured
actual executions, including timing, answers, provenance and blocked C.
Timing is single-machine case wall time; raw A includes geometry projection
and direct scanning, B uses an already-built database. No production latency
or cost claim.

## Actual same-model Snowflake A/B/C

This separate opt-in mode evaluates the same frozen guide
(`llama3.3-70b`, temperature 0, max 180 completion tokens) and common 24
questions for **three** data/retrieval arms:

| Arm | Data grounding | Named-block evidence |
|---|---|---|
| A_RAW | Deduplicated pinned raw VARIANT payload from landing; values read directly from source-specific fields; source geometry converted and spatial predicates evaluated directly | Literal street/block text search over descriptions reconstructed from raw fields |
| B_NORMALIZED | Existing typed Snowflake pilot views for observations/features/candidates | Literal text search over normalized descriptions |
| C_CORTEX | Same typed Snowflake pilot views | Actual Cortex Search top-5 response, including request ID |

The guide, model, parameters, typed plan grammar and V2 SQL guards are
the same in all arms. Explicit-ID questions have no retrieval in any arm.
Source and metric/year fields are validated, candidate queries remain
proximity only, unsafe writes do not execute, and no model-generated SQL
is executed. Raw/normalized exact text retrieval is deliberately simple and
can outperform semantic search on exact identifiers; do not assume
Cortex improves accuracy. Note the comparison changes multiple components
between A and C; B vs C isolates the named-block retrieval approach more
closely. The goal is traceable evidence, not guaranteeing a performance win.

Run only after explicitly authorizing credit consumption, verifying the
correct trial account and isolated `TG_PORTFOLIO_DEMO_DB.PILOT`. The SQL
worksheets under `warehouse_snowflake/cortex/holdout/` are generated from
the frozen questions (no expected answers are passed to the model).
Do not run the prior V1/V2 worksheet batches again for this experiment.

1. Run `01_setup.sql`. Verify 24 unique case rows, single expected gold
   and prompt hashes, 834 features, 1,760 observations and 638 candidates
   for each arm, zero feature/observation conflicts. Stop if any differ.
2. If necessary and separately authorized, resume **serving only** of
   the existing `TG_PUBLIC_SEARCH` service. Do not recreate the search index.
   Run `02_search.sql`: six literal retrieval results (A and B across
   three named queries) and three real C Search requests. No expected ID
   is supplied as input. Verify rows and C request IDs; do not tune.
3. Run six `03_*.sql` worksheets once each, checking cumulative counts
   after each (12 model responses per statement, **72 maximum**, no retries
   after an ambiguous outcome). If blocked, record missing cases and stop
   at the authorization or service limits. No cached response or simulation
   may be substituted. Explicit NOT EXISTS conditions prevent normal
   repeats; do not use parallel sessions or blindly retry a failed billable
   statement. If the setup is reused, first inspect existing case IDs,
   hashes and plan rows, and do not append duplicate evaluation attempts.
4. Run `04_export.sql`, export the final SELECT CSV with actual provider
   responses, metadata and retrieval, plan, guard, and answer for each
   arm/case. The scorer requires provider model/timestamp/token evidence,
   per-row frozen hashes, unique arm/case and C search request ID for named
   queries. Missing/malformed evidence is blocked, not scored as a match.
5. Run `05_query_history.sql`, export query IDs and statement-level duration,
   bytes scanned, query tag and inserted-row counts. The query history table function uses a bounded two-hour window and the
   isolated query tag to collect statements across worksheet sessions. Do not imply statement duration is individual model
   latency. No cost inference from empty account attribution.
6. Immediately suspend search indexing and serving and warehouse with
   `06_shutdown.sql`, even if evaluation fails; verify statuses. Do not
   drop source objects, prior experiment tables, or evidence.

Score actual export locally:
```sh
python -m eval.holdout.run --live-csv live_export.csv --out runs/holdout-live-001
```

`live_summary.json` reports actual executed/provider counts, match counts,
source provenance, abstention correctness, retrieval hits, reported token
counts and missing/blocked cases separately. `live_results.json` retains
actual response evidence alongside oracle answers. Preserve actual query
history IDs securely with the export; do not store credentials, auth
tokens, personal account identifiers or private cloud data. If live access/
credits are unavailable, claim only the local deterministic baselines; the
LLM comparison is unexecuted.

To regenerate identical **SQL** from the frozen question file (never
regenerate holdout questions after inference):
```sh
python -m warehouse_snowflake.cortex.holdout.generate_sql
```

## Captured real run (December 27, 2026 ET)

The 24 questions and V2 guide were frozen before cloud inference. A SQL setup
alias `rows` was changed to `case_row_count` after Snowflake rejected it; no
question, expected answer, prompt, model, or guard was changed. Preflight
verified 834 features, 1,760 observations, 638 proximity candidates per arm,
and zero conflicts. The existing Search service was resumed for serving only
before the three named-block searches.

| Arm | Actual provider executions | Matched | Provenance matches | Named-block retrieval hits | Provider tokens |
|---|---:|---:|---:|---:|---:|
| A_RAW | 24 | 24 | 21/21 | 3/3 | 11,347 |
| B_NORMALIZED | 24 | 24 | 21/21 | 3/3 | 11,347 |
| C_CORTEX | 24 | 24 | 21/21 | 3/3 | 12,301 |

Across the six successful 12-row inserts, **72 genuine Llama 3.3 70B
responses and 34,995 provider-reported tokens** were captured. All arms
correctly withheld unavailable answers, with zero falsely observed values
out of six unavailable cases per arm. Three actual Search requests returned
the intended station in the result list. The three arms tie on this small,
well-defined cohort; no accuracy gain from Cortex Search is demonstrated.
The prior simulated 720-run comparison is still historical simulation.
This experiment evaluates the frozen phase-2 planner/SQL guard, not the
additional conservative request gates in the integrated application.

The exports and local scorer outputs are under [evidence/live](evidence/live/).
Statement-level history records the initial setup syntax error and the
history query itself as running at capture; the six model inserts succeeded.
Individual model latency and final monetary cost were not measured.
`warehouse_shutdown.csv` and `search_shutdown.csv` verify TG_DEMO_WH,
Search indexing, and Search serving suspended. No indexing rebuild or
account-wide changes were made.
