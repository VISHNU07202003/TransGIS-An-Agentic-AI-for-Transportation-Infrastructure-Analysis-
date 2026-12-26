"""Ask a supported snapshot question and retrieve provenance locally (no LLM)."""
import argparse,json,sqlite3
from pathlib import Path
from .qa import answer,retrieve

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',required=True,type=Path);p.add_argument('--question',required=True);p.add_argument('--retrieve',action='store_true');a=p.parse_args()
    if not a.db.is_file():p.error('build the snapshot first')
    with sqlite3.connect(a.db.as_uri()+'?mode=ro' if a.db.is_absolute() else a.db.resolve().as_uri()+'?mode=ro',uri=True) as conn:
        report={'answer':answer(conn,a.question),'retrieval_is_advisory':True}
        if a.retrieve:report['retrieved_sources']=retrieve(conn,a.question)
        print(json.dumps(report,indent=2))
if __name__=='__main__':main()
