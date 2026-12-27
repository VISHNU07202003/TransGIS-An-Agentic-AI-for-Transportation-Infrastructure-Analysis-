"""Opt-in Snowflake connector validation. No credentials stored or printed.

Uses an explicit user-configured connection profile; no AI/serverless task execution.
Only operates on the dedicated TG_PORTFOLIO_DEMO_DB.PILOT namespace.
"""
import argparse,json
from pathlib import Path
from .pipeline import ROOT,load_sources,normalize,candidates

DB='TG_PORTFOLIO_DEMO_DB'; SCHEMA='PILOT'; WH='TG_DEMO_WH'

def inspect_rows(cur):
    cols=[c[0].lower() for c in cur.description];return [dict(zip(cols,r)) for r in cur.fetchall()]

def run(conn,folder,do_load=False,duplicate=False):
    summary=json.loads((folder/'summary.json').read_text());sid=summary['snapshot_id'];ids=[]
    manifest,raw=load_sources();fs,obs=normalize(manifest,raw);assert fs[0]['snapshot_id']==sid
    with conn.cursor() as cur:
        def execute(sql,params=None):
            cur.execute(sql,params);ids.append(cur.sfqid);return cur
        def scalar(sql,params):return execute(sql,params).fetchone()[0]
        try:
            if do_load:
                # Statements are fixed, reviewed SQL files; no user-generated SQL.
                for result in conn.execute_string((ROOT/'sql/01_setup.sql').read_text()):ids.append(result.sfqid)
            execute(f'USE WAREHOUSE {WH}');execute(f'USE DATABASE {DB}');execute(f'USE SCHEMA {SCHEMA}');execute("ALTER SESSION SET QUERY_TAG='transgis-snowpro-pilot', STATEMENT_TIMEOUT_IN_SECONDS=120")
            if do_load:
                for filename in ('features.ndjson','observations.ndjson'):
                    p=(folder/filename).resolve(strict=True)
                    if "'" in str(p) or '\n' in str(p):raise ValueError('unsupported path')
                    execute(f"PUT 'file://{p.as_posix()}' @TG_PUBLIC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE")
                for name,table in [('features','TG_FEATURE_LANDING'),('observations','TG_OBS_LANDING')]:
                    statement=f"COPY INTO {table}(payload,filename) FROM (SELECT $1,METADATA$FILENAME FROM @TG_PUBLIC_STAGE/{name}.ndjson) FILE_FORMAT=(FORMAT_NAME=TG_NDJSON) ON_ERROR=ABORT_STATEMENT"
                    execute(statement)
                    if duplicate:execute(statement+' FORCE=TRUE')
            counts={tam:scalar(f'SELECT COUNT(*) FROM {table} WHERE snapshot_id=%s',(sid,)) for tam,table in [('features','TG_FEATURES'),('observations','TG_OBSERVATIONS'),('feature_conflicts','TG_FEATURE_CONFLICTS'),('observation_conflicts','TG_OBS_CONFLICTS')]}
            counts['h3_mismatch']=scalar('SELECT COUNT(*) FROM TG_STATION_H3 WHERE snapshot_id=%s AND h3_cell9 IS DISTINCT FROM reference_h3_cell9',(sid,))
            assert counts=={'features':len(fs),'observations':len(obs),'feature_conflicts':0,'observation_conflicts':0,'h3_mismatch':0},counts
            execute('SELECT feature_id,payload_sha256 FROM TG_FEATURES WHERE snapshot_id=%s',(sid,));actual=inspect_rows(cur)
            assert len(actual)==len(fs) and {r['feature_id']:r['payload_sha256'] for r in actual}=={r['feature_id']:r['payload_sha256'] for r in fs}
            execute('SELECT observation_id,metric,observation_year,observation_value,status,source_field FROM TG_OBSERVATIONS WHERE snapshot_id=%s',(sid,));actual=inspect_rows(cur)
            wanted={r['observation_id']:(r['metric'],r['year'],r['value'],r['status'],r['source_field']) for r in obs}
            assert len(actual)==len(wanted) and {r['observation_id']:(r['metric'],r['observation_year'],r['observation_value'],r['status'],r['source_field']) for r in actual}==wanted
            execute('SELECT station_id,segment_id,distance_m FROM TG_CANDIDATES WHERE snapshot_id=%s',(sid,));actual=inspect_rows(cur)
            expected={(r['station_id'],r['segment_id']):r['distance_m'] for r in candidates(fs,101)}
            got={(r['station_id'],r['segment_id']):float(r['distance_m']) for r in actual}
            assert len(got)==len(actual),'duplicate candidate pair'
            exact={k for k,v in expected.items() if v<=100};ambiguous=[]
            for k in exact.symmetric_difference(got):
                d=expected.get(k)
                if d is None or abs(d-100)>1:raise AssertionError(f'candidate mismatch outside tolerance: {k}')
                ambiguous.append({'station_id':k[0],'segment_id':k[1],'projected_distance_m':d,'snowflake_distance_m':got.get(k)})
            max_delta=max((abs(got[k]-expected[k]) for k in got.keys() & expected.keys()),default=0)
            assert max_delta<=1.0, max_delta
            return {'snapshot_id':sid,'row_counts':counts,'features_hashes_matched':len(fs),'observation_records_matched':len(obs),'snowflake_candidates':len(got),'projected_candidates':len(exact),'boundary_differences':ambiguous,'max_distance_delta_m':max_delta,'scope':'new public source pilot; Snowflake great-circle vs local EPSG:6440 projected, 1 m tolerance; no canonical matches asserted','force_duplicate_copy':duplicate,'query_ids':ids}
        finally:
            if do_load:
                # Only the dedicated demo warehouse. Auto-suspend is configured even if this statement fails.
                execute(f'ALTER WAREHOUSE {WH} SUSPEND')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--profile',required=True);p.add_argument('--folder',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--execute-cloud',action='store_true');p.add_argument('--load',action='store_true');p.add_argument('--duplicate',action='store_true');a=p.parse_args()
    if not a.execute_cloud or (a.duplicate and not a.load):p.error('explicit --execute-cloud required; --duplicate requires --load')
    import snowflake.connector
    connection=snowflake.connector.connect(connection_name=a.profile)
    try:result=run(connection,a.folder,a.load,a.duplicate)
    finally:connection.close()
    a.output.write_text(json.dumps(result,indent=2,default=str)+'\n');print(json.dumps(result,indent=2,default=str))
if __name__=='__main__':main()
