USE DATABASE TG_PORTFOLIO_DEMO_DB;
USE SCHEMA PILOT;
USE WAREHOUSE TG_DEMO_WH;
ALTER SESSION SET QUERY_TAG='transgis-holdout-abc-v3', STATEMENT_TIMEOUT_IN_SECONDS=120;
-- A uses raw source text; B uses normalized descriptions; exact text lookup, no LLM.
-- Three named-block query strings are part of the frozen questions; no expected ID/value inserted.
INSERT INTO TG_HOLDOUT_ABC_RETRIEVAL
SELECT a.arm,c.case_id,OBJECT_CONSTRUCT('results',COALESCE(
 ARRAY_AGG(IFF(f.feature_id IS NOT NULL,OBJECT_CONSTRUCT('FEATURE_ID',f.feature_id,'DOCUMENT_TEXT',f.description,'SOURCE',f.source),NULL)) WITHIN GROUP (ORDER BY f.feature_id),ARRAY_CONSTRUCT()))
FROM TG_HOLDOUT_ABC_CASES c CROSS JOIN (SELECT column1 arm FROM VALUES('A_RAW'),('B_NORMALIZED')) a
LEFT JOIN TG_HOLDOUT_ARM_FEATURES f ON f.arm=a.arm AND f.source='gainesville' AND CONTAINS(UPPER(f.description),UPPER(c.search_query))
WHERE c.needs_search AND NOT EXISTS(SELECT 1 FROM TG_HOLDOUT_ABC_RETRIEVAL r WHERE r.arm=a.arm AND r.case_id=c.case_id)
GROUP BY a.arm,c.case_id;
-- Resume only existing service serving if needed/authorized; do not rebuild the index.
INSERT INTO TG_HOLDOUT_ABC_RETRIEVAL
SELECT 'C_CORTEX','H019',PARSE_JSON(SNOWFLAKE.CORTEX.SEARCH_PREVIEW('TG_PUBLIC_SEARCH','{"query":"SE 2ND AV block 900","columns":["FEATURE_ID","DOCUMENT_TEXT","SOURCE"],"filter":{"@eq":{"SOURCE":"gainesville"}},"limit":5}'))
WHERE NOT EXISTS(SELECT 1 FROM TG_HOLDOUT_ABC_RETRIEVAL WHERE arm='C_CORTEX' AND case_id='H019');
INSERT INTO TG_HOLDOUT_ABC_RETRIEVAL
SELECT 'C_CORTEX','H020',PARSE_JSON(SNOWFLAKE.CORTEX.SEARCH_PREVIEW('TG_PUBLIC_SEARCH','{"query":"NE 9TH ST block 1400","columns":["FEATURE_ID","DOCUMENT_TEXT","SOURCE"],"filter":{"@eq":{"SOURCE":"gainesville"}},"limit":5}'))
WHERE NOT EXISTS(SELECT 1 FROM TG_HOLDOUT_ABC_RETRIEVAL WHERE arm='C_CORTEX' AND case_id='H020');
INSERT INTO TG_HOLDOUT_ABC_RETRIEVAL
SELECT 'C_CORTEX','H021',PARSE_JSON(SNOWFLAKE.CORTEX.SEARCH_PREVIEW('TG_PUBLIC_SEARCH','{"query":"SW 4TH AV block 0","columns":["FEATURE_ID","DOCUMENT_TEXT","SOURCE"],"filter":{"@eq":{"SOURCE":"gainesville"}},"limit":5}'))
WHERE NOT EXISTS(SELECT 1 FROM TG_HOLDOUT_ABC_RETRIEVAL WHERE arm='C_CORTEX' AND case_id='H021');
SELECT arm,case_id,result FROM TG_HOLDOUT_ABC_RETRIEVAL ORDER BY arm,case_id;
