"""Run real deterministic query executions on new public snapshots, NOT the historical 720 simulated agent runs."""
import argparse,json,sqlite3,time,statistics
from contextlib import closing
from pathlib import Path
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from .pipeline import load_sources
from .qa import answer

def gold_questions():
    manifest,s=load_sources();out=[]
    def item(q,category,expected):out.append({'id':f'P{len(out)+1:03d}','question':q,'category':category,'expected':expected})
    for r in s['fdot']['features'][:20]:
        a=r['attributes'];item(f"What is the AADT for FDOT object {a['OBJECTID']} in {a['YEAR_']}?",'fdot_lookup',{'status':'OBSERVED','feature_id':f"fdot:{a['OBJECTID']}",'metric':'AADT','year':a['YEAR_'],'value':a['AADT'],'source_url':manifest['sources']['fdot']['url']})
    valid=[x for x in s['gainesville'] if float(x.get('adt_2014','0'))>0]
    missing=[x for x in s['gainesville'] if float(x.get('adt_2014','0'))<=0]
    for r in valid[:20]:item(f"What is the ADT for Gainesville station {r['station']} in 2014?",'city_lookup',{'status':'OBSERVED','feature_id':'gainesville:'+r['station'],'metric':'ADT','year':2014,'value':float(r['adt_2014']),'source_url':manifest['sources']['gainesville']['url']})
    for r in missing[:20]:item(f"What is the ADT for Gainesville station {r['station']} in 2014?",'no_data',{'status':'UNAVAILABLE','feature_id':'gainesville:'+r['station'],'value':None})
    for r in valid[20:25]:item(f"What is the source for Gainesville station {r['station']}?",'provenance',{'status':'OBSERVED','source_url':manifest['sources']['gainesville']['url'],'feature_id':'gainesville:'+r['station']})
    for r in s['fdot']['features'][20:25]:
        k=r['attributes']['OBJECTID'];item(f'What is the source for FDOT object {k}?','provenance',{'status':'OBSERVED','source_url':manifest['sources']['fdot']['url'],'feature_id':f'fdot:{k}'})
    # Independently brute-force candidate IDs from the raw source geometries, not the indexed output.
    project=Transformer.from_crs(4326,6440,always_xy=True).transform
    from shapely.geometry import LineString,MultiLineString
    lines=[(f"fdot:{r['attributes']['OBJECTID']}", transform(project,LineString(r['geometry']['paths'][0]) if len(r['geometry']['paths'])==1 else MultiLineString(r['geometry']['paths']))) for r in s['fdot']['features']]
    for r in s['gainesville'][:10]:
        point=transform(project,shape(r['the_geom']));key=r['station'];expected=sorted((float(point.distance(line)),fid) for fid,line in lines if point.distance(line)<=100)
        item(f'Which FDOT segments are within 100 meters of Gainesville station {key}?','candidate_lookup',{'status':'CANDIDATE_ONLY','candidate_ids':[fid for _,fid in expected]})
    assert len(out)==80
    return out

def run(db,out):
    cases=gold_questions();results=[]
    with closing(sqlite3.connect(db)) as conn:
        for case in cases:
            t=time.perf_counter_ns();actual=answer(conn,case['question']);elapsed=(time.perf_counter_ns()-t)/1e6
            if 'candidate_ids' in case['expected']:actual['candidate_ids']=[v['segment_id'] for v in actual['candidates']]
            match=all(actual.get(k)==v for k,v in case['expected'].items())
            results.append({**case,'actual':actual,'match':match,'latency_ms':elapsed})
    out.mkdir(parents=True,exist_ok=True);(out/'gold_questions.json').write_text(json.dumps(cases,indent=2)+'\n');(out/'real_local_runs.json').write_text(json.dumps(results,indent=2)+'\n')
    summary={'question_count':len(cases),'actual_executions':len(results),'matches':sum(x['match'] for x in results),'median_local_query_ms':statistics.median(x['latency_ms'] for x in results),'backend':'SQLite, strict deterministic planner, live query execution against captured source data','llm_calls':0,'production_or_llm_accuracy_claim':False}
    (out/'eval_summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2));assert all(x['match'] for x in results)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.db,a.out)
