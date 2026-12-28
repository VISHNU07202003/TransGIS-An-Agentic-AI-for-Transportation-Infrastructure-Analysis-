USE DATABASE TG_PORTFOLIO_DEMO_DB;
USE SCHEMA PILOT;
USE WAREHOUSE TG_DEMO_WH;
ALTER SESSION SET QUERY_TAG='transgis-holdout-abc-v3', STATEMENT_TIMEOUT_IN_SECONDS=120;
-- Export statement-level query IDs and durations separately, not per-case latency.
SELECT query_id,query_type,start_time,end_time,execution_status,total_elapsed_time,bytes_scanned,rows_inserted,query_tag
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY(END_TIME_RANGE_START=>DATEADD('hour',-2,CURRENT_TIMESTAMP()),RESULT_LIMIT=>1000))
WHERE query_tag='transgis-holdout-abc-v3' ORDER BY start_time;
