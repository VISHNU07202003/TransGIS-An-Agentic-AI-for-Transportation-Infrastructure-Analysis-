-- Optional separately approved AI lab; indexes incur serving/refresh costs, even when the warehouse sleeps.
-- Run only after 02_load validated. The source includes only public descriptions and provenance, no numeric answers in the index.
USE DATABASE TG_PORTFOLIO_DEMO_DB;
USE SCHEMA PILOT;
CREATE CORTEX SEARCH SERVICE TG_PUBLIC_SEARCH ON document_text
  ATTRIBUTES snapshot_id,feature_id,source
  WAREHOUSE=TG_DEMO_WH TARGET_LAG='1 day'
  AS SELECT document_text,snapshot_id,feature_id,source,source_url FROM TG_EVIDENCE_DOCUMENTS;
-- Retrieval text is advisory, never authoritative numeric evidence. Verify IDs against TG_PUBLIC_OBS.
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('TG_PUBLIC_SEARCH','{"query":"N MAIN ST","columns":["FEATURE_ID","SOURCE","SOURCE_URL"],"limit":5}');
-- Optional Analyst semantic view for non-additive measurements: only record counts, not sums of traffic values.
CREATE SEMANTIC VIEW TG_TRAFFIC_SEMANTICS
  TABLES (obs AS TG_PUBLIC_OBS PRIMARY KEY(snapshot_id,observation_id))
  FACTS (obs.traffic_value AS observation_value)
  DIMENSIONS (obs.source_name AS source,obs.metric_name AS metric,obs.year_number AS observation_year,obs.availability AS status,obs.source_feature AS feature_id,obs.snapshot_key AS snapshot_id)
  METRICS (obs.observation_count AS COUNT(obs.observation_id));
-- Analyst can suggest SQL over the semantic view; do not automatically execute generated SQL or combine ADT/AADT or years.
-- At end of explicitly approved experiment, inspect service state and suspend/drop only resources created for that experiment.
-- ALTER CORTEX SEARCH SERVICE TG_PUBLIC_SEARCH SUSPEND;
