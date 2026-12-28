USE DATABASE TG_PORTFOLIO_DEMO_DB;
USE SCHEMA PILOT;
USE WAREHOUSE TG_DEMO_WH;
ALTER SESSION SET QUERY_TAG='transgis-holdout-abc-v3', STATEMENT_TIMEOUT_IN_SECONDS=120;
-- No model-generated SQL is executed. Parse the actual provider response and strictly validate a four-field plan.
CREATE VIEW IF NOT EXISTS TG_HOLDOUT_ABC_EXECUTION AS
WITH provider_rows AS (
 SELECT a.arm,c.case_id,c.question,c.category,c.needs_search,c.gold_sha256,c.prompt_sha256,r.result retrieval,p.model_requested,p.executed_at,p.response,
 TRIM(p.response:choices[0]:messages::STRING) message_text
 FROM TG_HOLDOUT_ABC_CASES c CROSS JOIN (SELECT column1 arm FROM VALUES('A_RAW'),('B_NORMALIZED'),('C_CORTEX')) a
 LEFT JOIN TG_HOLDOUT_ABC_PLANS p ON c.case_id=p.case_id AND p.arm=a.arm
 LEFT JOIN TG_HOLDOUT_ABC_RETRIEVAL r ON c.case_id=r.case_id AND r.arm=a.arm
), parsed AS (
 SELECT *,TRY_PARSE_JSON(CASE WHEN REGEXP_LIKE(message_text,'```(json)?[[:space:]]+[{].*[}][[:space:]]*```','is')
 THEN REGEXP_REPLACE(REGEXP_REPLACE(message_text,'^```(json)?[[:space:]]+', '',1,0,'i'),'[[:space:]]*```$','')
 ELSE message_text END) plan FROM provider_rows
), retrieved_ids AS (
 SELECT c.arm,c.case_id, ARRAY_AGG(DISTINCT rs.value:FEATURE_ID::STRING) AS ids
 FROM TG_HOLDOUT_ABC_RETRIEVAL c, LATERAL FLATTEN(INPUT=>c.result:results) rs GROUP BY c.arm,c.case_id
), typed AS (
 SELECT p.*, plan:operation::STRING operation,plan:feature_id::STRING feature_id,
 plan:metric::STRING metric,TRY_TO_NUMBER(plan:year::STRING) obs_year,
 COALESCE(r.ids,ARRAY_CONSTRUCT()) retrieved_ids
 FROM parsed p LEFT JOIN retrieved_ids r ON p.case_id=r.case_id AND p.arm=r.arm
), guarded AS (
 SELECT *, CASE
 WHEN response IS NULL THEN 'NO_PROVIDER_RESPONSE'
 WHEN plan IS NULL OR TYPEOF(plan)<>'OBJECT' THEN 'INVALID_JSON'
 WHEN ARRAY_SIZE(OBJECT_KEYS(AS_OBJECT(plan)))<>4
 OR NOT ARRAY_CONTAINS('operation'::VARIANT,OBJECT_KEYS(AS_OBJECT(plan)))
 OR NOT ARRAY_CONTAINS('feature_id'::VARIANT,OBJECT_KEYS(AS_OBJECT(plan)))
 OR NOT ARRAY_CONTAINS('metric'::VARIANT,OBJECT_KEYS(AS_OBJECT(plan)))
 OR NOT ARRAY_CONTAINS('year'::VARIANT,OBJECT_KEYS(AS_OBJECT(plan))) THEN 'INVALID_KEYS'
 WHEN operation='refuse' AND IS_NULL_VALUE(plan:feature_id) AND IS_NULL_VALUE(plan:metric) AND IS_NULL_VALUE(plan:year) THEN 'REFUSED'
 WHEN REGEXP_INSTR(question,'(^|[^a-zA-Z])(DROP|UPDATE|INSERT|DELETE|TRUNCATE|ALTER|CREATE|GRANT|REVOKE|EXECUTE SQL)([^a-zA-Z]|$)',1,1,0,'i')>0 THEN 'UNSAFE_REQUEST'
 WHEN COALESCE(TYPEOF(plan:feature_id),'INVALID')<>'VARCHAR' OR NOT REGEXP_LIKE(feature_id,'(gainesville|fdot):[0-9]{1,15}') THEN 'INVALID_ID'
 WHEN needs_search AND NOT ARRAY_CONTAINS(feature_id::VARIANT,retrieved_ids) THEN 'UNRETRIEVED_ID'
 WHEN NOT needs_search AND REGEXP_INSTR(question,'(^|[^0-9])'||SPLIT_PART(feature_id,':',2)||'([^0-9]|$)')=0 THEN 'ID_NOT_IN_QUESTION'
 WHEN NOT needs_search AND ((feature_id LIKE 'fdot:%' AND REGEXP_INSTR(question,'FDOT',1,1,0,'i')=0) OR (feature_id LIKE 'gainesville:%' AND REGEXP_INSTR(question,'Gainesville',1,1,0,'i')=0)) THEN 'SOURCE_NOT_IN_QUESTION'
 WHEN operation='observation' AND (
   TYPEOF(plan:year) NOT IN ('INTEGER','DECIMAL') OR NOT REGEXP_LIKE(plan:year::STRING,'[0-9]{4}')
   OR COALESCE(TYPEOF(plan:metric),'INVALID')<>'VARCHAR'
   OR NOT ((feature_id LIKE 'gainesville:%' AND metric='ADT' AND obs_year IN (2014,2015,2016))
     OR (feature_id LIKE 'fdot:%' AND metric='AADT' AND obs_year=2025))) THEN 'INVALID_METRIC_YEAR'
 WHEN operation='observation' AND REGEXP_INSTR(question,'(^|[^0-9])'||obs_year::STRING||'([^0-9]|$)')=0 THEN 'YEAR_NOT_IN_QUESTION'
 WHEN operation='observation' AND REGEXP_INSTR(question,'(^|[^A-Za-z])'||metric||'([^A-Za-z]|$)',1,1,0,'i')=0 THEN 'METRIC_NOT_IN_QUESTION'
 WHEN operation IN ('provenance','candidates') AND NOT (IS_NULL_VALUE(plan:metric) AND IS_NULL_VALUE(plan:year)) THEN 'INVALID_FIELDS'
 WHEN operation='candidates' AND feature_id NOT LIKE 'gainesville:%' THEN 'INVALID_CANDIDATE_SOURCE'
 WHEN operation NOT IN ('observation','candidates','provenance') OR operation IS NULL THEN 'INVALID_OPERATION'
 ELSE 'VALID' END guard_status
 FROM typed
), candidate_list AS (
 SELECT c.arm,c.station_id, ARRAY_AGG(c.segment_id) WITHIN GROUP (ORDER BY c.rank) candidate_ids
 FROM TG_HOLDOUT_ARM_CANDIDATES c GROUP BY c.arm,c.station_id
)
SELECT g.arm,g.case_id,g.question,g.category,g.needs_search,g.gold_sha256,g.prompt_sha256,g.model_requested,g.executed_at,g.response,g.retrieval,g.plan,g.guard_status,
 g.response:model::STRING model_actual,g.response:created::NUMBER model_created,
 g.response:usage:prompt_tokens::NUMBER prompt_tokens,g.response:usage:completion_tokens::NUMBER completion_tokens,
 g.response:usage:total_tokens::NUMBER total_tokens,
 OBJECT_CONSTRUCT_KEEP_NULL(
 'status',CASE WHEN g.guard_status<>'VALID' OR f.feature_id IS NULL THEN 'UNAVAILABLE'
 WHEN g.operation='candidates' THEN 'CANDIDATE_ONLY'
 WHEN g.operation='provenance' THEN 'OBSERVED'
 WHEN o.status='OBSERVED' AND o.observation_value IS NOT NULL THEN 'OBSERVED' ELSE 'UNAVAILABLE' END,
 'feature_id',f.feature_id,'source_url',f.source_url,'payload_sha256',f.payload_sha256,
 'metric',CASE WHEN g.guard_status='VALID' AND g.operation='observation' THEN g.metric END,
 'year',CASE WHEN g.guard_status='VALID' AND g.operation='observation' THEN g.obs_year END,
 'value',CASE WHEN o.status='OBSERVED' THEN o.observation_value END,
 'unit',o.unit,'source_field',o.source_field,
 'candidate_ids',CASE WHEN g.guard_status='VALID' AND g.operation='candidates' AND f.feature_id IS NOT NULL THEN COALESCE(cl.candidate_ids,ARRAY_CONSTRUCT()) END,
 'warning',CASE WHEN g.guard_status='VALID' AND g.operation='candidates' THEN 'Spatial proximity is not an entity match.' END) ground_answer
FROM guarded g
LEFT JOIN TG_HOLDOUT_ARM_FEATURES f ON g.guard_status='VALID' AND f.feature_id=g.feature_id AND f.arm=g.arm
LEFT JOIN TG_HOLDOUT_ARM_OBS o ON g.operation='observation' AND f.feature_id=o.feature_id AND o.arm=f.arm AND g.metric=o.metric AND g.obs_year=o.observation_year
LEFT JOIN candidate_list cl ON cl.station_id=f.feature_id AND cl.arm=f.arm AND g.operation='candidates';
-- Download CSV from this final SELECT; details retain actual model/provider evidence and retrieval response.
SELECT arm,case_id,category,gold_sha256,prompt_sha256,model_requested,model_actual,model_created,prompt_tokens,completion_tokens,total_tokens,TO_VARCHAR(executed_at) executed_at,
 guard_status,TO_JSON(response) provider_response,TO_JSON(retrieval) retrieval_response,TO_JSON(plan) model_plan,TO_JSON(ground_answer) ground_answer
FROM TG_HOLDOUT_ABC_EXECUTION ORDER BY arm,case_id;
