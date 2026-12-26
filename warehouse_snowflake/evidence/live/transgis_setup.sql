-- RUN ONLY after approval in a new dedicated portfolio database, not original project schemas.
-- No account-wide CREATE OR REPLACE, no automatic serverless tasks/AI.
CREATE WAREHOUSE IF NOT EXISTS TG_DEMO_WH WAREHOUSE_SIZE='XSMALL' AUTO_SUSPEND=60 AUTO_RESUME=TRUE INITIALLY_SUSPENDED=TRUE STATEMENT_TIMEOUT_IN_SECONDS=120;
CREATE DATABASE IF NOT EXISTS TG_PORTFOLIO_DEMO_DB DATA_RETENTION_TIME_IN_DAYS=1;
CREATE SCHEMA IF NOT EXISTS TG_PORTFOLIO_DEMO_DB.PILOT;
USE WAREHOUSE TG_DEMO_WH;
USE DATABASE TG_PORTFOLIO_DEMO_DB;
USE SCHEMA PILOT;
ALTER SESSION SET QUERY_TAG='transgis-snowpro-pilot', STATEMENT_TIMEOUT_IN_SECONDS=120;
CREATE STAGE IF NOT EXISTS TG_PUBLIC_STAGE DIRECTORY=(ENABLE=TRUE);
CREATE FILE FORMAT IF NOT EXISTS TG_NDJSON TYPE=JSON STRIP_OUTER_ARRAY=FALSE;
CREATE TABLE IF NOT EXISTS TG_FEATURE_LANDING (payload VARIANT, filename VARCHAR, loaded_at TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP());
CREATE TABLE IF NOT EXISTS TG_OBS_LANDING (payload VARIANT, filename VARCHAR, loaded_at TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP());
-- Standard-table uniqueness constraints in Snowflake are not enforced; conflict views below fail closed.
CREATE VIEW IF NOT EXISTS TG_FEATURE_CONFLICTS AS
SELECT payload:snapshot_id::STRING snapshot_id,payload:feature_id::STRING feature_id,COUNT(DISTINCT TO_JSON(payload)) variants
FROM TG_FEATURE_LANDING GROUP BY 1,2 HAVING COUNT(DISTINCT TO_JSON(payload))<>1;
CREATE VIEW IF NOT EXISTS TG_OBS_CONFLICTS AS
SELECT payload:snapshot_id::STRING snapshot_id,payload:observation_id::STRING observation_id,COUNT(DISTINCT TO_JSON(payload)) variants
FROM TG_OBS_LANDING GROUP BY 1,2 HAVING COUNT(DISTINCT TO_JSON(payload))<>1;
CREATE VIEW IF NOT EXISTS TG_FEATURES AS
WITH ranked AS (SELECT payload,ROW_NUMBER() OVER(PARTITION BY payload:snapshot_id::STRING,payload:feature_id::STRING ORDER BY loaded_at,filename) rn FROM TG_FEATURE_LANDING)
SELECT payload:snapshot_id::STRING snapshot_id,payload:feature_id::STRING feature_id,payload:source::STRING source,
       payload:source_key::STRING source_key,payload:description::STRING description,payload:source_url::STRING source_url,
       payload:retrieved_utc::TIMESTAMP_TZ retrieved_utc,payload:raw raw_payload,payload:payload_sha256::STRING payload_sha256,
       TO_GEOGRAPHY(TO_JSON(payload:geometry)) geo,payload:h3_cell9::NUMBER reference_h3_cell9
FROM ranked r WHERE rn=1 AND NOT EXISTS (SELECT 1 FROM TG_FEATURE_CONFLICTS c WHERE c.snapshot_id=r.payload:snapshot_id::STRING AND c.feature_id=r.payload:feature_id::STRING);
CREATE VIEW IF NOT EXISTS TG_OBSERVATIONS AS
WITH ranked AS (SELECT payload,ROW_NUMBER() OVER(PARTITION BY payload:snapshot_id::STRING,payload:observation_id::STRING ORDER BY loaded_at,filename) rn FROM TG_OBS_LANDING)
SELECT r.payload:snapshot_id::STRING snapshot_id,r.payload:observation_id::STRING observation_id,r.payload:feature_id::STRING feature_id,
 r.payload:metric::STRING metric,r.payload:year::INT observation_year,TRY_TO_DOUBLE(r.payload:value::STRING) observation_value,
 r.payload:unit::STRING unit,r.payload:status::STRING status,r.payload:source_field::STRING source_field
FROM ranked r JOIN TG_FEATURES f ON r.payload:snapshot_id::STRING=f.snapshot_id AND r.payload:feature_id::STRING=f.feature_id
WHERE rn=1 AND NOT EXISTS(SELECT 1 FROM TG_OBS_CONFLICTS c WHERE c.snapshot_id=r.payload:snapshot_id::STRING AND c.observation_id=r.payload:observation_id::STRING);
CREATE VIEW IF NOT EXISTS TG_STATION_H3 AS
SELECT snapshot_id,feature_id,H3_POINT_TO_CELL(geo,9) h3_cell9,reference_h3_cell9 FROM TG_FEATURES WHERE source='gainesville';
CREATE VIEW IF NOT EXISTS TG_CANDIDATES AS
SELECT p.snapshot_id,p.feature_id station_id,e.feature_id segment_id,ST_DISTANCE(p.geo,e.geo) distance_m,
 ROW_NUMBER() OVER(PARTITION BY p.snapshot_id,p.feature_id ORDER BY ST_DISTANCE(p.geo,e.geo),e.feature_id) rank,'CANDIDATE_ONLY' status
FROM TG_FEATURES p JOIN TG_FEATURES e ON p.snapshot_id=e.snapshot_id AND p.source='gainesville' AND e.source='fdot' AND ST_DWITHIN(p.geo,e.geo,100);
CREATE SECURE VIEW IF NOT EXISTS TG_PUBLIC_OBS AS
SELECT o.snapshot_id,o.observation_id,o.feature_id,o.metric,o.observation_year,o.observation_value,o.unit,o.status,f.source,f.description,f.source_url
FROM TG_OBSERVATIONS o JOIN TG_FEATURES f ON o.snapshot_id=f.snapshot_id AND o.feature_id=f.feature_id;
CREATE VIEW IF NOT EXISTS TG_EVIDENCE_DOCUMENTS AS
SELECT snapshot_id,feature_id,source,source_url,description AS document_text FROM TG_FEATURES;
