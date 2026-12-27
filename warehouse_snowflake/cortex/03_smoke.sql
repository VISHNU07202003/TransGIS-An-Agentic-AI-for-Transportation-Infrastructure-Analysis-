USE DATABASE TG_PORTFOLIO_DEMO_DB;
USE SCHEMA PILOT;
USE WAREHOUSE TG_DEMO_WH;
ALTER SESSION SET QUERY_TAG='transgis-cortex-v1', STATEMENT_TIMEOUT_IN_SECONDS=120;
SELECT AI_COMPLETE(model=>'llama3.3-70b',prompt=>'Return one JSON object with operation refuse.',model_parameters=>{'temperature':0,'max_tokens':80},show_details=>TRUE);
