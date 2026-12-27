"""Normalize immutable official snapshots and prepare auditable spatial candidates.

This is a new source-level pilot, NOT the unavailable original canonical DB.
Distances propose candidates only; no historical entity IDs are fabricated.
"""
from __future__ import annotations
import argparse, hashlib, json, sqlite3, math
from contextlib import closing
from pathlib import Path
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree
import h3

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'

def canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)

def sha(value):
    return hashlib.sha256(canon(value).encode()).hexdigest()

def load_sources(data=DATA):
    manifest = json.loads((data/'manifest.json').read_text())
    sources = {}
    for name, meta in manifest['sources'].items():
        raw = (data/f'{name}.json').read_bytes()
        if hashlib.sha256(raw).hexdigest() != meta['sha256']:
            raise ValueError(f'snapshot checksum mismatch: {name}')
        sources[name] = json.loads(raw)
        count = len(sources[name] if name=='gainesville' else sources[name]['features'])
        if count != meta['count']:
            raise ValueError(f'snapshot row count changed: {name}')
    return manifest, sources

def positive(v):
    if v is None or v == '': return None
    n = float(v)
    if not math.isfinite(n): raise ValueError('invalid observation')
    return int(n) if n > 0 and n.is_integer() else n if n > 0 else None

def normalize(manifest, sources):
    version = sha(manifest)[:20]
    features, obs = [], []
    def add_feature(source, key, geom, description, raw):
        if not key: raise ValueError('missing source id')
        g=shape(geom)
        if g.is_empty or not g.is_valid or any(abs(x)>limit for x,limit in zip(g.bounds,[180,90,180,90])):
            raise ValueError('invalid geometry')
        key = f'{source}:{key}'
        f={'feature_id':key,'source':source,'source_key':key.split(':',1)[1], 'snapshot_id':version,
           'geometry':geom,'description':description,'source_url':manifest['sources'][source]['url'],
           'retrieved_utc':manifest['captured_utc'],'raw':raw,'payload_sha256':sha(raw),
           'h3_cell9':h3.str_to_int(h3.latlng_to_cell(g.y,g.x,9)) if g.geom_type=='Point' else None}
        features.append(f)
        return key
    def add_obs(fid, metric, year, value, field):
        v=positive(value)
        obs.append({'observation_id':f'{fid}:{metric}:{year}','feature_id':fid,'snapshot_id':version,
                    'metric':metric,'year':year,'value':v,'unit':'vehicles/day',
                    'status':'OBSERVED' if v is not None else 'UNAVAILABLE', 'source_field':field,
                    'raw_value':value})
    for row in sources['gainesville']:
        fid=add_feature('gainesville',row['station'],row['the_geom'],f"Station {row['station']} {row.get('street','')} block {row.get('block','')}",row)
        for year in (2014,2015,2016):
            field=f'adt_{year}';add_obs(fid,'ADT',year,row.get(field),field)
    for row in sources['fdot']['features']:
        a=row['attributes']; paths=row['geometry']['paths'];geom={'type':'LineString','coordinates':paths[0]} if len(paths)==1 else {'type':'MultiLineString','coordinates':paths}
        fid=add_feature('fdot',str(a['OBJECTID']),geom,f"Roadway {a['ROADWAY']} {a.get('DESC_FRM','')} to {a.get('DESC_TO','')}",row)
        add_obs(fid,'AADT',int(a['YEAR_']),a.get('AADT'),'AADT')
    for rows,key in [(features,'feature_id'),(obs,'observation_id')]:
        if len({x[key] for x in rows}) != len(rows): raise ValueError(f'duplicate {key}')
    return features,obs

def candidates(features,radius=100):
    # Local reference uses the projected Florida North metre CRS, not Snowflake's sphere.
    project=Transformer.from_crs(4326,6440,always_xy=True).transform
    points=[f for f in features if f['source']=='gainesville']
    edges=[f for f in features if f['source']=='fdot']
    geoms=[transform(project,shape(f['geometry'])) for f in edges]
    index=STRtree(geoms)
    out=[]
    for p in points:
        pt=transform(project,shape(p['geometry']))
        hits=[]
        for i in index.query(pt,predicate='dwithin',distance=radius):
            hits.append((pt.distance(geoms[int(i)]),edges[int(i)]['feature_id']))
        for rank,(distance,eid) in enumerate(sorted(hits),1):
            out.append({'station_id':p['feature_id'],'segment_id':eid,'distance_m':round(distance,6),
                        'rank':rank,'status':'CANDIDATE_ONLY','snapshot_id':p['snapshot_id']})
    return out

def sqlite_store(path,features,obs,pairs):
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript('''CREATE TABLE features(feature_id TEXT PRIMARY KEY, source TEXT NOT NULL, source_key TEXT NOT NULL, description TEXT NOT NULL, source_url TEXT NOT NULL, retrieved_utc TEXT NOT NULL, h3_cell9 INTEGER, payload_sha256 TEXT NOT NULL);
CREATE TABLE observations(observation_id TEXT PRIMARY KEY, feature_id TEXT NOT NULL REFERENCES features(feature_id), metric TEXT NOT NULL, year INTEGER NOT NULL, value REAL, unit TEXT NOT NULL, status TEXT NOT NULL, source_field TEXT NOT NULL, UNIQUE(feature_id,metric,year));
CREATE TABLE candidates(station_id TEXT NOT NULL REFERENCES features(feature_id), segment_id TEXT NOT NULL REFERENCES features(feature_id), distance_m REAL NOT NULL, rank INTEGER NOT NULL, status TEXT NOT NULL, PRIMARY KEY(station_id,segment_id));
CREATE VIRTUAL TABLE evidence_search USING fts5(feature_id UNINDEXED, description, source UNINDEXED);
''')
        conn.execute('PRAGMA foreign_keys=ON')
        conn.executemany('INSERT INTO features VALUES (:feature_id,:source,:source_key,:description,:source_url,:retrieved_utc,:h3_cell9,:payload_sha256)',features)
        conn.executemany('INSERT INTO observations VALUES (:observation_id,:feature_id,:metric,:year,:value,:unit,:status,:source_field)',obs)
        conn.executemany('INSERT INTO candidates VALUES (:station_id,:segment_id,:distance_m,:rank,:status)',pairs)
        conn.executemany('INSERT INTO evidence_search VALUES (:feature_id,:description,:source)',features)
        conn.commit()

def write_lines(path, rows):
    path.write_text(''.join(canon(r)+'\n' for r in rows), encoding='utf-8')

def build(out,data=DATA):
    out.mkdir(parents=True, exist_ok=True)
    manifest, sources=load_sources(data);fs,obs=normalize(manifest,sources);pairs=candidates(fs)
    db=out/'transgis.db'
    if db.exists(): raise FileExistsError('use a new output directory; existing database is untouched')
    for name,rows in [('features',fs),('observations',obs),('candidate_reference',pairs)]:
        write_lines(out/(name+'.ndjson'),rows)
    sqlite_store(db,fs,obs,pairs)
    counts={'snapshot_id':fs[0]['snapshot_id'],'features':len(fs),'station_points':sum(f['source']=='gainesville' for f in fs),'fdot_segments':sum(f['source']=='fdot' for f in fs),'observations':len(obs),'observed':sum(o['status']=='OBSERVED' for o in obs),'unavailable':sum(o['status']=='UNAVAILABLE' for o in obs),'candidate_pairs':len(pairs),'stations_with_candidates':len({p['station_id'] for p in pairs}),'unique_h3_cells':len({f['h3_cell9'] for f in fs if f['h3_cell9'] is not None}),'radius_m':100,'canonical_associations_created':0,'source_scope':'fresh public bounded snapshot, not original canonical data'}
    (out/'summary.json').write_text(json.dumps(counts,indent=2)+'\n');return counts

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args();print(json.dumps(build(a.out),indent=2))
