"""Create bounded, opt-in Snowflake worksheets for 24 frozen cases × three actual LLM arms."""
import json
from pathlib import Path

from eval.holdout.run import frozen_cases
from warehouse_snowflake.cortex.generate import qstr
from warehouse_snowflake.cortex.generate_v2 import GUIDE_V2

HERE = Path(__file__).resolve().parent
TAG = "transgis-holdout-abc-v3"
CASE = "TG_HOLDOUT_ABC_CASES"
RET = "TG_HOLDOUT_ABC_RETRIEVAL"
PLANS = "TG_HOLDOUT_ABC_PLANS"
ARMS = ("A_RAW", "B_NORMALIZED", "C_CORTEX")
HEAD = f"""USE DATABASE TG_PORTFOLIO_DEMO_DB;
USE SCHEMA PILOT;
USE WAREHOUSE TG_DEMO_WH;
ALTER SESSION SET QUERY_TAG='{TAG}', STATEMENT_TIMEOUT_IN_SECONDS=120;
"""
RAW_VIEWS = '''
-- Keep the original raw fields; both arms are pinned to the same source snapshot.
-- A reads raw payload fields directly, not the normalized observation view.
CREATE VIEW IF NOT EXISTS TG_HOLDOUT_RAW_FEATURES AS
WITH d AS (
 SELECT payload,ROW_NUMBER() OVER(PARTITION BY payload:snapshot_id::STRING,payload:feature_id::STRING ORDER BY loaded_at,filename) rn
 FROM TG_FEATURE_LANDING WHERE payload:snapshot_id::STRING='e386b69be5a68d3be110')
SELECT payload:feature_id::STRING feature_id, payload:source::STRING source,
 payload:source_url::STRING source_url,payload:payload_sha256::STRING payload_sha256,payload:raw raw_payload,
 CASE WHEN payload:source::STRING='gainesville' THEN
  'Station '||payload:raw:station::STRING||' '||COALESCE(payload:raw:street::STRING,'')||' block '||COALESCE(payload:raw:block::STRING,'')
 ELSE 'Roadway '||payload:raw:attributes:ROADWAY::STRING||' '||COALESCE(payload:raw:attributes:DESC_FRM::STRING,'')||' to '||COALESCE(payload:raw:attributes:DESC_TO::STRING,'') END description,
 TO_GEOGRAPHY(TO_JSON(CASE WHEN payload:source::STRING='gainesville' THEN payload:raw:the_geom
 ELSE OBJECT_CONSTRUCT('type',IFF(ARRAY_SIZE(payload:raw:geometry:paths)=1,'LineString','MultiLineString'),
  'coordinates',IFF(ARRAY_SIZE(payload:raw:geometry:paths)=1,payload:raw:geometry:paths[0],payload:raw:geometry:paths)) END)) geo
FROM d WHERE rn=1 AND NOT EXISTS(SELECT 1 FROM TG_FEATURE_CONFLICTS c
 WHERE c.snapshot_id=d.payload:snapshot_id::STRING AND c.feature_id=d.payload:feature_id::STRING);
CREATE VIEW IF NOT EXISTS TG_HOLDOUT_RAW_OBS AS
WITH city AS (
 SELECT f.feature_id,'ADT' metric,y.obs_year,TRY_TO_DOUBLE(CASE y.obs_year WHEN 2014 THEN f.raw_payload:adt_2014::STRING WHEN 2015 THEN f.raw_payload:adt_2015::STRING ELSE f.raw_payload:adt_2016::STRING END) v,
 'adt_'||y.obs_year::STRING source_field
 FROM TG_HOLDOUT_RAW_FEATURES f CROSS JOIN (SELECT column1::INT obs_year FROM VALUES(2014),(2015),(2016)) y WHERE f.source='gainesville'),
raw_obs AS (
 SELECT * FROM city UNION ALL
 SELECT feature_id,'AADT',raw_payload:attributes:YEAR_::INT,TRY_TO_DOUBLE(raw_payload:attributes:AADT::STRING),'AADT'
 FROM TG_HOLDOUT_RAW_FEATURES WHERE source='fdot')
SELECT feature_id,metric,obs_year observation_year,IFF(v>0,v,NULL) observation_value,
 IFF(v>0,'OBSERVED','UNAVAILABLE') status,'vehicles/day' unit,source_field FROM raw_obs;
CREATE VIEW IF NOT EXISTS TG_HOLDOUT_ARM_FEATURES AS
SELECT 'A_RAW' arm,feature_id,source,source_url,payload_sha256,description FROM TG_HOLDOUT_RAW_FEATURES
UNION ALL SELECT a.arm,f.feature_id,f.source,f.source_url,f.payload_sha256,f.description
 FROM TG_FEATURES f CROSS JOIN (SELECT column1 arm FROM VALUES('B_NORMALIZED'),('C_CORTEX')) a WHERE f.snapshot_id='e386b69be5a68d3be110';
CREATE VIEW IF NOT EXISTS TG_HOLDOUT_ARM_OBS AS
SELECT 'A_RAW' arm,feature_id,metric,observation_year,observation_value,status,unit,source_field FROM TG_HOLDOUT_RAW_OBS
UNION ALL SELECT a.arm,o.feature_id,o.metric,o.observation_year,o.observation_value,o.status,o.unit,o.source_field
 FROM TG_OBSERVATIONS o CROSS JOIN (SELECT column1 arm FROM VALUES('B_NORMALIZED'),('C_CORTEX')) a WHERE o.snapshot_id='e386b69be5a68d3be110';
CREATE VIEW IF NOT EXISTS TG_HOLDOUT_ARM_CANDIDATES AS
SELECT 'A_RAW' arm,p.feature_id station_id,e.feature_id segment_id,
 ROW_NUMBER() OVER(PARTITION BY p.feature_id ORDER BY ST_DISTANCE(p.geo,e.geo),e.feature_id) rank
 FROM TG_HOLDOUT_RAW_FEATURES p JOIN TG_HOLDOUT_RAW_FEATURES e ON p.source='gainesville' AND e.source='fdot' AND ST_DWITHIN(p.geo,e.geo,100)
UNION ALL SELECT a.arm,c.station_id,c.segment_id,c.rank FROM TG_CANDIDATES c
 CROSS JOIN (SELECT column1 arm FROM VALUES('B_NORMALIZED'),('C_CORTEX')) a WHERE c.snapshot_id='e386b69be5a68d3be110';
'''


def main():
    m, cases = frozen_cases()
    # No expected answer or resolved gold identifier is inserted into the database.
    vals = ",\n".join("(" + ",".join([qstr(c["id"]), qstr(c["question"]), qstr(c["category"]), str(c["rag"]).upper(),
                       qstr(c["query"]) if c["query"] else "NULL", qstr(m["gold_sha256"]), qstr(m["prompt_sha256"])]) + ")" for c in cases)
    setup = HEAD + f"""-- Explicit one-time setup: do not overwrite any prior experiment.
CREATE TABLE IF NOT EXISTS {CASE}(case_id VARCHAR,question VARCHAR,category VARCHAR,needs_search BOOLEAN,search_query VARCHAR,gold_sha256 VARCHAR,prompt_sha256 VARCHAR);
CREATE TABLE IF NOT EXISTS {RET}(arm VARCHAR,case_id VARCHAR,result VARIANT);
CREATE TABLE IF NOT EXISTS {PLANS}(arm VARCHAR,case_id VARCHAR,model_requested VARCHAR,response VARIANT,executed_at TIMESTAMP_LTZ);
INSERT INTO {CASE}
SELECT column1,column2,column3,column4,column5,column6,column7 FROM VALUES
{vals}
QUALIFY NOT EXISTS(SELECT 1 FROM {CASE});
SELECT COUNT(*) AS case_row_count, COUNT(DISTINCT case_id) unique_cases, COUNT(DISTINCT gold_sha256) gold_versions, COUNT(DISTINCT prompt_sha256) prompt_versions FROM {CASE};
"""
    # QUALIFY needs a window function. Replace with a simple WHERE against constants.
    setup = setup.replace("QUALIFY NOT EXISTS", "WHERE NOT EXISTS")
    setup += RAW_VIEWS + """
-- Verify 834 features / 1760 observations per arm, zero conflicts, before invoking AI.
SELECT arm,'features' metric,COUNT(*) n FROM TG_HOLDOUT_ARM_FEATURES GROUP BY arm
UNION ALL SELECT arm,'observations',COUNT(*) FROM TG_HOLDOUT_ARM_OBS GROUP BY arm
UNION ALL SELECT arm,'candidate_pairs',COUNT(*) FROM TG_HOLDOUT_ARM_CANDIDATES GROUP BY arm
UNION ALL SELECT 'ALL','feature_conflicts',COUNT(*) FROM TG_FEATURE_CONFLICTS WHERE snapshot_id='e386b69be5a68d3be110'
UNION ALL SELECT 'ALL','observation_conflicts',COUNT(*) FROM TG_OBS_CONFLICTS WHERE snapshot_id='e386b69be5a68d3be110';
"""
    (HERE / "01_setup.sql").write_text(setup)
    search = HEAD + f"""-- A uses raw source text; B uses normalized descriptions; exact text lookup, no LLM.
-- Three named-block query strings are part of the frozen questions; no expected ID/value inserted.
INSERT INTO {RET}
SELECT a.arm,c.case_id,OBJECT_CONSTRUCT('results',COALESCE(
 ARRAY_AGG(IFF(f.feature_id IS NOT NULL,OBJECT_CONSTRUCT('FEATURE_ID',f.feature_id,'DOCUMENT_TEXT',f.description,'SOURCE',f.source),NULL)) WITHIN GROUP (ORDER BY f.feature_id),ARRAY_CONSTRUCT()))
FROM {CASE} c CROSS JOIN (SELECT column1 arm FROM VALUES('A_RAW'),('B_NORMALIZED')) a
LEFT JOIN TG_HOLDOUT_ARM_FEATURES f ON f.arm=a.arm AND f.source='gainesville' AND CONTAINS(UPPER(f.description),UPPER(c.search_query))
WHERE c.needs_search AND NOT EXISTS(SELECT 1 FROM {RET} r WHERE r.arm=a.arm AND r.case_id=c.case_id)
GROUP BY a.arm,c.case_id;
-- Resume only existing service serving if needed/authorized; do not rebuild the index.
"""
    for c in cases:
        if not c["rag"]:
            continue
        payload = json.dumps(dict(query=c["query"], columns=["FEATURE_ID", "DOCUMENT_TEXT", "SOURCE"], filter={"@eq": {"SOURCE": "gainesville"}}, limit=5), separators=(",", ":"))
        search += f"""INSERT INTO {RET}
SELECT 'C_CORTEX','{c['id']}',PARSE_JSON(SNOWFLAKE.CORTEX.SEARCH_PREVIEW('TG_PUBLIC_SEARCH',{qstr(payload)}))
WHERE NOT EXISTS(SELECT 1 FROM {RET} WHERE arm='C_CORTEX' AND case_id='{c['id']}');
"""
    search += f"SELECT arm,case_id,result FROM {RET} ORDER BY arm,case_id;\n"
    (HERE / "02_search.sql").write_text(search)
    for n, (lo, hi) in enumerate((("H001", "H012"), ("H013", "H024")), 1):
        for arm in ARMS:
            b = HEAD + f"""-- Maximum 12 model responses in this worksheet. Never rerun blindly after a failed statement.
INSERT INTO {PLANS}
SELECT '{arm}', c.case_id,'llama3.3-70b',
 PARSE_JSON(AI_COMPLETE(model=>'llama3.3-70b',
  prompt=>{qstr(GUIDE_V2)} || ' QUESTION: ' || c.question || ' RETRIEVED: ' || COALESCE(TO_JSON(r.result:results),'[]'),
  model_parameters=>{{'temperature':0,'max_tokens':180}},show_details=>TRUE)),
 CURRENT_TIMESTAMP()
FROM {CASE} c LEFT JOIN {RET} r ON c.case_id=r.case_id AND r.arm='{arm}'
WHERE c.case_id BETWEEN '{lo}' AND '{hi}'
 AND (NOT c.needs_search OR r.result:results IS NOT NULL)
 AND c.gold_sha256='{m['gold_sha256']}' AND c.prompt_sha256='{m['prompt_sha256']}'
 AND NOT EXISTS(SELECT 1 FROM {PLANS} p WHERE p.arm='{arm}' AND p.case_id=c.case_id);
SELECT arm,COUNT(*) recorded_rows FROM {PLANS} GROUP BY arm ORDER BY arm;
"""
            (HERE / f"03_{arm}_{n}.sql").write_text(b)

    # Keep V2 planner and guard unchanged; change only arm-scoped inputs/joins in a new view.
    export = (HERE.parent / "v2_03_grounded_export.sql").read_text()
    export = export.replace("transgis-cortex-v2", TAG).replace("TG_CORTEX_EXECUTION_V2", "TG_HOLDOUT_ABC_EXECUTION")
    export = export.replace("TG_CORTEX_CASES", CASE).replace("TG_CORTEX_RETRIEVAL", RET).replace("TG_CORTEX_PLANS_V2", PLANS)
    export = export.replace("SELECT c.case_id,c.question,c.category,c.needs_search,r.result retrieval,p.model_requested,p.executed_at,p.response,",
                            "SELECT a.arm,c.case_id,c.question,c.category,c.needs_search,c.gold_sha256,c.prompt_sha256,r.result retrieval,p.model_requested,p.executed_at,p.response,")
    export = export.replace(f"FROM {CASE} c\n LEFT JOIN {PLANS} p ON c.case_id=p.case_id\n LEFT JOIN {RET} r ON c.case_id=r.case_id",
                            f"FROM {CASE} c CROSS JOIN (SELECT column1 arm FROM VALUES('A_RAW'),('B_NORMALIZED'),('C_CORTEX')) a\n LEFT JOIN {PLANS} p ON c.case_id=p.case_id AND p.arm=a.arm\n LEFT JOIN {RET} r ON c.case_id=r.case_id AND r.arm=a.arm")
    export = export.replace("SELECT c.case_id, ARRAY_AGG", "SELECT c.arm,c.case_id, ARRAY_AGG")
    export = export.replace("rs GROUP BY c.case_id", "rs GROUP BY c.arm,c.case_id")
    export = export.replace("ON p.case_id=r.case_id", "ON p.case_id=r.case_id AND p.arm=r.arm")
    export = export.replace("SELECT c.station_id, ARRAY_AGG", "SELECT c.arm,c.station_id, ARRAY_AGG")
    export = export.replace("FROM TG_CANDIDATES c WHERE c.snapshot_id='e386b69be5a68d3be110' GROUP BY c.station_id",
                            "FROM TG_HOLDOUT_ARM_CANDIDATES c GROUP BY c.arm,c.station_id")
    export = export.replace("SELECT g.case_id,g.question,g.category,g.needs_search", "SELECT g.arm,g.case_id,g.question,g.category,g.needs_search,g.gold_sha256,g.prompt_sha256")
    export = export.replace("LEFT JOIN TG_FEATURES f ON g.guard_status='VALID' AND f.feature_id=g.feature_id AND f.snapshot_id='e386b69be5a68d3be110'",
                            "LEFT JOIN TG_HOLDOUT_ARM_FEATURES f ON g.guard_status='VALID' AND f.feature_id=g.feature_id AND f.arm=g.arm")
    export = export.replace("LEFT JOIN TG_OBSERVATIONS o ON g.operation='observation' AND f.feature_id=o.feature_id AND o.snapshot_id=f.snapshot_id",
                            "LEFT JOIN TG_HOLDOUT_ARM_OBS o ON g.operation='observation' AND f.feature_id=o.feature_id AND o.arm=f.arm")
    export = export.replace("ON cl.station_id=f.feature_id AND g.operation='candidates'", "ON cl.station_id=f.feature_id AND cl.arm=f.arm AND g.operation='candidates'")
    export = export.replace("SELECT case_id,category,model_requested", "SELECT arm,case_id,category,gold_sha256,prompt_sha256,model_requested")
    export = export.replace("ORDER BY case_id;", "ORDER BY arm,case_id;")
    assert "FROM TG_CANDIDATES c" not in export and "LEFT JOIN TG_FEATURES f" not in export and "LEFT JOIN TG_OBSERVATIONS o" not in export
    assert "g.arm" in export and "p.arm=a.arm" in export
    (HERE / "04_export.sql").write_text(export)
    (HERE / "05_query_history.sql").write_text(HEAD + f"""-- Export statement-level query IDs and durations separately, not per-case latency.
SELECT query_id,query_type,start_time,end_time,execution_status,total_elapsed_time,bytes_scanned,rows_inserted,query_tag
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY(END_TIME_RANGE_START=>DATEADD('hour',-2,CURRENT_TIMESTAMP()),RESULT_LIMIT=>1000))
WHERE query_tag='{TAG}' ORDER BY start_time;
""")
    (HERE / "06_shutdown.sql").write_text((HERE.parent / "06_shutdown.sql").read_text())

if __name__ == "__main__":
    main()
