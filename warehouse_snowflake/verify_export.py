"""Verify the actual Snowsight CSV against the frozen public snapshot offline."""
import csv,json,argparse
from pathlib import Path
from .pipeline import load_sources,normalize,candidates

def verify(export,counts):
    m,raw=load_sources();fs,obs=normalize(m,raw);local=candidates(fs);wide=candidates(fs,101)
    with open(export,newline='',encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
    groups={k:{} for k in ('FEATURE','OBSERVATION','H3','CANDIDATE')}
    for r in rows:
        g=groups[r['KIND']];key=(r['ID'],r['SECONDARY_ID']) if r['KIND']=='CANDIDATE' else r['ID'];assert key not in g,key;g[key]=r
    assert {k:v['SECONDARY_ID'] for k,v in groups['FEATURE'].items()}=={f['feature_id']:f['payload_sha256'] for f in fs}
    assert {k:int(v['H3']) for k,v in groups['H3'].items()}=={f['feature_id']:f['h3_cell9'] for f in fs if f['h3_cell9'] is not None}
    actual={k:(v['SECONDARY_ID'],v['METRIC'],int(v['OBS_YEAR']),float(v['NUMERIC_VALUE']) if v['NUMERIC_VALUE']!='' else None,v['STATUS'],v['SOURCE_FIELD']) for k,v in groups['OBSERVATION'].items()}
    assert actual=={o['observation_id']:(o['feature_id'],o['metric'],o['year'],o['value'],o['status'],o['source_field']) for o in obs}
    assert all(r['STATUS']=='CANDIDATE_ONLY' for r in groups['CANDIDATE'].values())
    got={k:float(r['DISTANCE_M']) for k,r in groups['CANDIDATE'].items()};expected={(r['station_id'],r['segment_id']):r['distance_m'] for r in local};tolerance={(r['station_id'],r['segment_id']):r['distance_m'] for r in wide};boundary=[]
    for k in expected.keys()^got.keys():
        value=tolerance.get(k);assert value is not None and abs(value-100)<=1,k;boundary.append({'pair':k,'projected_distance_m':value,'cloud_distance_m':got.get(k)})
    max_delta=max(abs(v-tolerance[k]) for k,v in got.items());assert max_delta<=1.0,max_delta
    with open(counts,newline='',encoding='utf-8-sig') as f:metrics={r['METRIC']:int(r['N']) for r in csv.DictReader(f)}
    assert metrics=={'features':834,'observations':1760,'observed':435,'unavailable':1325,'feature_conflicts':0,'observation_conflicts':0,'h3_mismatch':0,'feature_landing':1668,'obs_landing':3520,'candidates':len(got)},metrics
    return {'export_rows':len(rows),'exact_feature_hashes':len(fs),'exact_observations':len(obs),'exact_h3_points':len(groups['H3']),'snowflake_candidates':len(got),'local_candidates':len(expected),'boundary_differences':boundary,'max_distance_difference_m':max_delta,'distance_tolerance_m':1.0,'duplicate_stage_copy_reconciled':True,'metrics':metrics,'scope':'public FDOT and Gainesville source records, not original canonical system; H3 and exact candidate IDs plus toleranced distance comparison; no Cortex/LLM calls'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--export',type=Path,required=True);p.add_argument('--counts',type=Path,required=True);p.add_argument('--out',type=Path);a=p.parse_args();r=verify(a.export,a.counts);s=json.dumps(r,indent=2);print(s)
    if a.out:a.out.write_text(s+'\n')
