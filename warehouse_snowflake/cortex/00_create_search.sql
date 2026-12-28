USE DATABASE TG_PORTFOLIO_DEMO_DB;
USE SCHEMA PILOT;
USE WAREHOUSE TG_DEMO_WH;
-- Materialize public descriptions only, because change tracking on the complex source view is unsupported.
CREATE TABLE IF NOT EXISTS TG_CORTEX_DOCS AS
SELECT CONCAT(feature_id,' ',document_text) AS document_text,snapshot_id,feature_id,source,source_url
FROM TG_EVIDENCE_DOCUMENTS WHERE snapshot_id='e386b69be5a68d3be110';
ALTER TABLE TG_CORTEX_DOCS SET CHANGE_TRACKING=TRUE;
CREATE CORTEX SEARCH SERVICE IF NOT EXISTS TG_PUBLIC_SEARCH ON document_text
 ATTRIBUTES snapshot_id,feature_id,source WAREHOUSE=TG_DEMO_WH TARGET_LAG='1 day'
 AS SELECT document_text,snapshot_id,feature_id,source,source_url FROM TG_CORTEX_DOCS;
SHOW CORTEX SEARCH SERVICES LIKE 'TG_PUBLIC_SEARCH';
