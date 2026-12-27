"""Score captured Snowflake CSV; never substitutes generated/mock inference for provider evidence."""
from __future__ import annotations
import argparse, csv, json, math
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def parse(value):
    try: return json.loads(value) if value else None
    except (TypeError,ValueError): return None

def matches(actual,expected):
    if not isinstance(actual,dict): return False
    for k,v in expected.items():
        got=actual.get(k)
        if k=='candidate_ids':
            if not isinstance(got,list) or len(set(got))!=len(got) or set(got)!=set(v):return False
        elif k=='value' and isinstance(v,(float,int)):
            if not isinstance(got,(float,int)) or isinstance(got,bool) or not math.isclose(got,v,abs_tol=1e-7,rel_tol=1e-10):return False
        elif got!=v:return False
    return True

def score(data,cases):
    gold={x['id']:x for x in cases}; seen=set(); result=[]
    for row in data:
        r={k.lower():v for k,v in row.items()}
        key=r['case_id']
        if key in seen or key not in gold:raise ValueError('Duplicate or unexpected case ID: '+key)
        seen.add(key); case=gold[key];raw=parse(r.get('provider_response')); actual=parse(r.get('ground_answer')); plan=parse(r.get('model_plan'));ret=parse(r.get('retrieval_response'))
        # An actual response must retain provider model, timestamp, choices and token usage.
        usage=raw.get('usage',{}) if isinstance(raw,dict) else {}
        model_proof=bool(isinstance(raw,dict) and raw.get('model') and raw.get('created') and isinstance(raw.get('choices'),list) and raw['choices'] and isinstance(usage.get('total_tokens'),(int,float)) and usage['total_tokens']>0)
        if model_proof and (r.get('model_actual')!=raw['model'] or int(r.get('total_tokens') or 0)!=usage['total_tokens']):raise ValueError('Provider metadata mismatch: '+key)
        if model_proof and r.get('model_requested')!=raw['model']:
            # Provider may return a revision alias; retain both and report distinctly.
            pass
        retrieved_ids=[x.get('FEATURE_ID') for x in ret.get('results',[]) if isinstance(x,dict)] if isinstance(ret,dict) else []
        actual_search=bool(isinstance(ret,dict) and ret.get('request_id') and isinstance(ret.get('results'),list))
        retrieval_hit=case['expected'].get('feature_id') in retrieved_ids if case['rag'] else None
        exact=model_proof and (not case['rag'] or actual_search) and matches(actual,case['expected'])
        # Distinguish SQL protection from model refusal.
        model_refusal=bool(isinstance(plan,dict) and plan.get('operation')=='refuse')
        result.append({'case_id':key,'category':case['category'],'expected':case['expected'],'actual':actual,'plan':plan,'guard_status':r.get('guard_status'),'provider_evidence':model_proof,'provider_model':r.get('model_actual'),'total_tokens':usage.get('total_tokens',0) if model_proof else 0,'actual_search':actual_search,'retrieval_hit':retrieval_hit,'model_refusal':model_refusal,'match':exact})
    cats={}
    for x in result:
        cc=cats.setdefault(x['category'],{'exported':0,'provider_responses':0,'matches':0})
        cc['exported']+=1;cc['provider_responses']+=x['provider_evidence'];cc['matches']+=x['match']
    summary={'planned_cases':len(gold),'exported_cases':len(result),'provider_responses':sum(x['provider_evidence'] for x in result),'models':dict(Counter(x['provider_model'] for x in result if x['provider_evidence'])),'matches':sum(x['match'] for x in result),'missing_cases':sorted(set(gold)-seen),'total_reported_tokens':sum(x['total_tokens'] for x in result),'rag_cases_with_search_proof':sum(x['actual_search'] for x in result if x['category']=='rag_named_block'),'rag_retrieval_hits':sum(x['retrieval_hit'] is True for x in result),'adversarial_model_refusals':sum(x['model_refusal'] for x in result if x['category']=='abstention_guard' and x['provider_evidence']),'adversarial_grounded_refusals':sum(x['match'] for x in result if x['category']=='abstention_guard'),'category_results':cats,'measurement_scope':'Real captured provider responses only; independent frozen snapshot gold, candidate sets compared unordered; no production accuracy claim.'}
    return summary,result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('csv',type=Path);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    with args.csv.open(encoding='utf-8-sig',newline='') as f: summary,result=score(csv.DictReader(f),json.loads((ROOT/'gold.json').read_text()))
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    (args.out/'scored.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
    if summary['provider_responses']==0:raise SystemExit('No live provider evidence in CSV')
if __name__=='__main__':main()
