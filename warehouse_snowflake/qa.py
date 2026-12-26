"""Grounded source lookup and retrieval for the snapshot pilot; no LLM calls.

The strict planner deliberately rejects unsupported wording instead of guessing.
Cortex/LLM planners may propose the same typed operations, never arbitrary SQL.
"""
from __future__ import annotations
import re, sqlite3


def plan(question):
    q=question.strip()
    a=re.fullmatch(r'What is the (ADT|AADT) for (Gainesville station|FDOT object) ([0-9]+) in (\d{4})\?',q,re.I)
    if a:
        metric,kind,key,year=a.groups();source='gainesville' if kind.lower().startswith('gainesville') else 'fdot'
        if (source,metric.upper()) not in {('gainesville','ADT'),('fdot','AADT')}: return None
        return {'operation':'observation','feature_id':f'{source}:{key}','metric':metric.upper(),'year':int(year)}
    a=re.fullmatch(r'What is the source for (Gainesville station|FDOT object) ([0-9]+)\?',q,re.I)
    if a:
        kind,key=a.groups();return {'operation':'provenance','feature_id':('gainesville' if kind.lower().startswith('gainesville') else 'fdot')+':'+key}
    a=re.fullmatch(r'Which FDOT segments are within 100 meters of Gainesville station ([0-9]+)\?',q,re.I)
    if a:return {'operation':'candidates','feature_id':'gainesville:'+a[1]}
    return None


def execute(conn, p):
    if not p:return {'status':'UNAVAILABLE','reason':'Unsupported or ambiguous request'}
    conn.row_factory=sqlite3.Row
    f=conn.execute('SELECT * FROM features WHERE feature_id=?',(p['feature_id'],)).fetchone()
    if not f:return {'status':'UNAVAILABLE','reason':'Unknown source identifier'}
    provenance={'feature_id':f['feature_id'],'source_url':f['source_url'],'source':f['source'],'payload_sha256':f['payload_sha256']}
    if p['operation']=='provenance': return {'status':'OBSERVED',**provenance}
    if p['operation']=='observation':
        o=conn.execute('SELECT * FROM observations WHERE feature_id=? AND metric=? AND year=?',(p['feature_id'],p['metric'],p['year'])).fetchone()
        if o is None or o['status']!='OBSERVED' or o['value'] is None:
            return {'status':'UNAVAILABLE',**provenance,'metric':p['metric'],'year':p['year'],'value':None}
        return {'status':'OBSERVED',**provenance,'metric':o['metric'],'year':o['year'],'value':o['value'],'unit':o['unit'],'source_field':o['source_field']}
    if p['operation']=='candidates':
        rows=conn.execute('SELECT c.segment_id,c.distance_m,f.source_url FROM candidates c JOIN features f ON c.segment_id=f.feature_id WHERE c.station_id=? ORDER BY c.rank',(p['feature_id'],)).fetchall()
        return {'status':'CANDIDATE_ONLY',**provenance,'radius_m':100,'candidates':[dict(x) for x in rows],'warning':'Spatial proximity is not an entity match.'}
    return {'status':'UNAVAILABLE','reason':'Unsupported operation'}


def answer(conn,question):return execute(conn,plan(question))


def retrieve(conn,text,limit=5):
    # FTS retrieval over descriptions only; no numeric observations in search index.
    tokens=re.findall(r'[A-Za-z0-9]+',text)[:12]
    if not tokens:return []
    query=' OR '.join('"'+token+'"' for token in tokens)
    conn.row_factory=sqlite3.Row
    return [dict(x) for x in conn.execute('SELECT f.feature_id,f.description,f.source_url FROM evidence_search e JOIN features f ON e.feature_id=f.feature_id WHERE evidence_search MATCH ? ORDER BY bm25(evidence_search),f.feature_id LIMIT ?',(query,max(1,min(limit,20))))]
