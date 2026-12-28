"""Opt-in live Cortex RAG CLI. Never executes model-supplied SQL."""
import argparse,json,re
from .generate_v2 import GUIDE_V2
SID='e386b69be5a68d3be110'
MODEL='llama3.3-70b'
SERVICE='TG_PORTFOLIO_DEMO_DB.PILOT.TG_PUBLIC_SEARCH'
UNSAFE=r'\b(drop|update|insert|delete|truncate|alter|create|grant|revoke|execute sql)\b'

def parse_plan(message):
    if not isinstance(message,str):return None
    msg=message.strip()
    fence=re.fullmatch(r"```(?:json)?\s+(\{.*\})\s*```",msg,re.I|re.S)
    if fence:msg=fence.group(1)
    try:return json.loads(msg)
    except (ValueError,TypeError):return None

def validate(question,plan,retrieval,requires_search):
    if not isinstance(plan,dict) or set(plan)!={'operation','feature_id','metric','year'}:return 'INVALID_KEYS'
    op,fid,metric,year=[plan[k] for k in ('operation','feature_id','metric','year')]
    if op=='refuse' and fid is metric is year is None:return 'REFUSED'
    if re.search(UNSAFE,question,re.I):return 'UNSAFE_REQUEST'
    if not isinstance(fid,str) or not re.fullmatch(r'(gainesville|fdot):[0-9]{1,15}',fid):return 'INVALID_ID'
    if requires_search:
        ids={x.get('FEATURE_ID') for x in retrieval.get('results',[]) if isinstance(x,dict)}
        if fid not in ids:return 'UNRETRIEVED_ID'
    elif not re.search(r'(?<![0-9])'+re.escape(fid.split(':')[1])+r'(?![0-9])',question):return 'ID_NOT_IN_QUESTION'
    if op=='observation':
        if type(year) is not int or not ((fid.startswith('gainesville:') and metric=='ADT' and year in (2014,2015,2016)) or (fid.startswith('fdot:') and metric=='AADT' and year==2025)):return 'INVALID_METRIC_YEAR'
    elif op in ('provenance','candidates'):
        if metric is not None or year is not None:return 'INVALID_FIELDS'
        if op=='candidates' and not fid.startswith('gainesville:'):return 'INVALID_CANDIDATE_SOURCE'
    else:return 'INVALID_OPERATION'
    return 'VALID'

def ask(conn,question,search=True,*,plan_validator=None,statement_timeout_seconds=120,query_tag="transgis-cortex-ask-v2",pin_search=False):
    if not 1<=len(question)<=500: raise ValueError('Question must be 1–500 characters')
    if type(statement_timeout_seconds) is not int or not 1<=statement_timeout_seconds<=120:raise ValueError('Invalid statement timeout')
    if not isinstance(query_tag,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',query_tag):raise ValueError('Invalid query tag')
    ids=[]; retrieval={}
    with conn.cursor() as cur:
        def query(sql,params=()):
            cur.execute(sql,params);ids.append(cur.sfqid);return cur
        query('USE WAREHOUSE TG_DEMO_WH')
        query('USE DATABASE TG_PORTFOLIO_DEMO_DB')
        query('USE SCHEMA PILOT')
        query(f"ALTER SESSION SET QUERY_TAG='{query_tag}',STATEMENT_TIMEOUT_IN_SECONDS={statement_timeout_seconds}")
        if search:
            # Snowflake pyformat binds safely substitute literal strings; SEARCH_PREVIEW only accepts constants.
            search_request=dict(query=question,columns=['FEATURE_ID','DOCUMENT_TEXT','SOURCE'],limit=5)
            if pin_search:search_request['filter']={'@eq':{'SNAPSHOT_ID':SID}}
            req=json.dumps(search_request)
            retrieval=json.loads(query("SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW(%s,%s)",(SERVICE,req)).fetchone()[0])
        prompt=GUIDE_V2+' QUESTION: '+question+' RETRIEVED: '+json.dumps(retrieval.get('results',[]))
        raw=json.loads(query("SELECT AI_COMPLETE(model=>%s,prompt=>%s,model_parameters=>{'temperature':0,'max_tokens':180},show_details=>TRUE)",(MODEL,prompt)).fetchone()[0])
        try:plan=parse_plan(raw['choices'][0]['messages'])
        except (ValueError,KeyError,TypeError,IndexError):plan=None
        guard=validate(question,plan,retrieval,search)
        if guard=='VALID' and plan_validator is not None:guard=plan_validator(plan,retrieval)
        answer={'status':'UNAVAILABLE'}
        if guard=='VALID':
            fid=plan['feature_id']
            feature=query('SELECT source_url,payload_sha256 FROM TG_FEATURES WHERE snapshot_id=%s AND feature_id=%s',(SID,fid)).fetchone()
            if feature:
                answer.update(feature_id=fid,source_url=feature[0],payload_sha256=feature[1])
                op=plan['operation']
                if op=='provenance':answer['status']='OBSERVED'
                elif op=='observation':
                    answer.update(metric=plan['metric'],year=plan['year'],value=None)
                    row=query('SELECT observation_value,status,unit,source_field FROM TG_OBSERVATIONS WHERE snapshot_id=%s AND feature_id=%s AND metric=%s AND observation_year=%s',(SID,fid,plan['metric'],plan['year'])).fetchone()
                    if row and row[1]=='OBSERVED' and row[0] is not None:answer.update(status='OBSERVED',value=float(row[0]),unit=row[2],source_field=row[3])
                elif op=='candidates':
                    rows=query('SELECT c.segment_id,c.distance_m,f.source_url FROM TG_CANDIDATES c JOIN TG_FEATURES f ON c.snapshot_id=f.snapshot_id AND c.segment_id=f.feature_id WHERE c.snapshot_id=%s AND c.station_id=%s ORDER BY c.rank',(SID,fid)).fetchall()
                    answer.update(status='CANDIDATE_ONLY',candidates=[dict(segment_id=r[0],distance_m=float(r[1]),source_url=r[2]) for r in rows],warning='Spatial proximity is not an entity match.')
        return {'answer':answer,'guard_status':guard,'model_plan':plan,'provider_response':raw,'retrieval_response':retrieval,'query_ids':ids}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('question');ap.add_argument('--profile',required=True);ap.add_argument('--no-search',action='store_true');ap.add_argument('--execute-cloud',action='store_true');a=ap.parse_args()
    if not a.execute_cloud:ap.error('explicit --execute-cloud is required; Cortex services incur credits')
    import snowflake.connector
    conn=snowflake.connector.connect(connection_name=a.profile,paramstyle='pyformat')
    try:print(json.dumps(ask(conn,a.question,not a.no_search),indent=2,default=str))
    finally:conn.close()
if __name__=='__main__':main()
