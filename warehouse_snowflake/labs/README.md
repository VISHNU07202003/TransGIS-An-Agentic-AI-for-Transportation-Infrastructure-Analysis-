# SnowPro Core hands-on labs: bounded TransGIS pilot

These manual SQL worksheets complement the original pilot. They exercise real Snowflake object types and controls, independently of the original GIS sources and Cortex benchmark. Executing the worksheets is not itself evidence of SnowPro certification or a verified result. Record only observed results in evidence.

## Prerequisites and execution
Use one Snowflake worksheet/session in the authorised demo account, with `ACCOUNTADMIN` and the existing `TG_PORTFOLIO_DEMO_DB.PILOT` and `TG_DEMO_WH` pilot. Review live warehouse size/auto-suspend and keep X-Small. All creation is limited to fresh `TG_LAB_*_V1` names and one temporary reader role. Do not run if any of those names already exist unexpectedly; do not replace existing data. No account-wide policy, role or privilege changes except creating and removing the isolated lab role, with SELECT on a single secure view and USAGE on its parent objects and the demo warehouse. Do not use credentials in source. Use the worksheet's original primary/secondary role configuration after the test. Keep the warehouse suspended after all other active project work, not while Cortex work is running.

1. `01_setup_time_travel.sql`: create three synthetic rows, zero-copy clone, delete one row from the lab table, query the historical state before the exact deletion query, clone that state and restore only the missing row. Capture the DELETE query ID, counts (after deletion=2, clone=3, historical=3, recovered=3) and restored IDs. If the worksheet cannot substitute session variables in the historical clauses, replace only the query ID with a single-quoted exact value captured from the DELETE. Do not substitute an approximate timestamp.
2. `02_rbac_setup.sql`: grant the temporary reader role to the current user only, record its grants, switch primary role and explicitly disable secondary roles. Verify three rows from the secure view. Run the commented base-table SELECT separately and record the actual access denial (or unexpected success, which fails the isolation test). If the SQL client does not accept `IDENTIFIER($TG_LAB_USER)` in the role grant, substitute the logged-in user's exact quoted identifier. Never alter PUBLIC or assign a reader privilege to every user. No DML denial test is necessary.
3. `03_rbac_finish.sql`: return to ACCOUNTADMIN, revoke the temporary grant from the same user, show grants, drop the temporary role. Perform this even if the denial check fails.
4. `04_stream_task_setup.sql`: a separate two-event append-only CDC dataset; creates its task suspended, inserts events, inspects stream, executes task once manually. No resuming, recurring schedule, general EXECUTE TASK grant, or serverless compute. If the owner lacks EXECUTE TASK, do not grant a global privilege: record the blocker. No retries while task is executing or uncertain.
5. `05_stream_task_verify.sql`: after the task reaches terminal success in TASK_HISTORY, capture actual run ID/state and audit rows, verify two distinct events and an empty consumed stream; confirm task remains suspended. Declaring a task or inserting rows alone is not adequate evidence.
6. `06_cost_monitor.sql`: run identical bounded candidate-count queries with cached results disabled and enabled, capture query IDs and actual elapsed times/bytes. These are measurement examples, not a controlled performance benchmark. Query Attribution History may lag up to 8 hours; Warehouse Metering History can lag 3 hours or more for cloud services and attribution. Empty history means not yet available or no matching measurement, never zero credits. Warehouse usage includes unrelated work on the same demo resource and idle time; per-query attribution excludes idle time. Neither is billed dollars without pricing/billing data. Do not infer savings from one example or assume cache reuse solely because enabled. Preserve query IDs for later read-only reconciliation, rather than keeping the warehouse running.
7. `07_suspend_and_cleanup.sql`: after verifying terminal task history, suspend/drop the lab task and drop its stream to ensure no ongoing work. Keep tiny evidence tables until captured; optional commented cleanup is confined to those lab objects. Coordinate with the Cortex operator before suspending the shared warehouse. Verify warehouse state with SHOW WAREHOUSES. Restore prior session role/secondary-role configuration if needed.

## Evidence record
Store exported results with timestamp, exact SQL file/hash and query IDs. The JSON example in `evidence_template.json` starts as unexecuted; do not replace nulls with assumed success. Keep raw tabular query evidence alongside any summary. Record separately: successful setup, successful execution, expected negative verification (RBAC), attribution pending, and shutdown. Redact the user/account name before committing a public repository; no credentials, tokens, account-wide exports, or incidental private rows.

## Official reference materials
- [Snowflake Time Travel](https://docs.snowflake.com/en/user-guide/data-time-travel)
- [AT | BEFORE](https://docs.snowflake.com/en/sql-reference/constructs/at-before)
- [CREATE ... CLONE](https://docs.snowflake.com/en/sql-reference/sql/create-clone)
- [GRANT ROLE](https://docs.snowflake.com/en/sql-reference/sql/grant-role)
- [USE SECONDARY ROLES](https://docs.snowflake.com/en/sql-reference/sql/use-secondary-roles)
- [Introduction to streams](https://docs.snowflake.com/en/user-guide/streams-intro)
- [EXECUTE TASK](https://docs.snowflake.com/en/sql-reference/sql/execute-task)
- [TASK_HISTORY](https://docs.snowflake.com/en/sql-reference/functions/task_history)
- [Query Attribution History](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)
- [Warehouse Metering History](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)

## Actual lab results (2026-12-27 ET)

- Time Travel and both zero-copy clones retained/restored 3 rows. Query-history
  export records the successful deletion, clone, historical clone and restore.
- The temporary reader role without secondary roles got 3 rows from the secure
  view. Direct base-table SELECT failed with Snowflake error 2003. The role was
  revoked and dropped; SHOW ROLES then returned 0 rows. The exact case-sensitive
  account object name required quoting for grant/revoke; the portable script
  now constructs a quoted identifier. No user name is recorded in public evidence.
- One manual CDC task succeeded, 2 distinct audit events, stream empty. The
  lab task and stream were subsequently removed.
- Two query-history records reported 814 ms and 395 ms, each scanning 2,011,136
  bytes. Cached-result setting was changed but reuse is not established; do
  not infer savings. The observed hourly metering snapshot included 0.104083334
  credits for TG_DEMO_WH in the current account-usage hour and 0.023669168 for an
  earlier hour. These are partial hour snapshots, include other pilot work, and
  do not include all Cortex charges or final billing. Per-query attribution
  returned zero rows at execution; this means pending/unavailable, not zero cost.
- Final warehouse suspension was verified. Search was separately suspended.

Raw exports are in `evidence/`. Run
`python -m warehouse_snowflake.labs.verify` for an offline evidence integrity check.
