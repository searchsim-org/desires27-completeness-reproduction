#!/usr/bin/env python3
"""Remote work queue for native Codex annotations, never an API client."""
import argparse,hashlib,json,os,sys
from pathlib import Path
from prepare_followup import parse_units
ROOT=Path('__COMPLETENESS_ARCHIVE__/additional-perspectives-20261105-01')
WORK=ROOT/'subscription-full'

def sources():return sorted([json.loads(s) for s in (ROOT/'prepared/sources.jsonl').read_text().splitlines()],key=lambda x:x['source_id'])
def partition(i):return i%3

def put(i,units,origin):
    ss=sources();s=ss[i]
    if parse_units({'units':units},s['text']) is None:raise ValueError('Invalid schema or nonverbatim evidence at index '+str(i))
    d=WORK/'primary';d.mkdir(parents=True,exist_ok=True);p=d/(s['source_id']+'.json')
    row={'source_id':s['source_id'],'index':i,'units':units,'annotation_source':'native_codex_subagent','model':'inherited Codex model; exact backend snapshot unavailable','annotator_role':origin,'human_label':False}
    if p.exists():
        old=json.loads(p.read_text())
        if old['units']!=units:raise ValueError('Conflicting existing annotation; overwrite forbidden')
        return False
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(row,f,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())
    return True

def status():
    ss=sources();done={p.stem for p in (WORK/'primary').glob('*.json')}
    return {'total_sources':len(ss),'completed':len(done),'partitions':{str(k):{'planned':sum(partition(i)==k for i in range(len(ss))),'done':sum(partition(i)==k and s['source_id'] in done for i,s in enumerate(ss))} for k in range(3)},'external_API_calls':0}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['show','save','status','import-pilot']);ap.add_argument('--partition',type=int,choices=[0,1,2]);ap.add_argument('--count',type=int,default=12);a=ap.parse_args();WORK.mkdir(mode=0o700,exist_ok=True)
    if a.mode=='status':print(json.dumps(status()));return
    ss=sources()
    if a.mode=='import-pilot':
        byid={s['source_id']:i for i,s in enumerate(ss)};n=0
        for line in (ROOT/'subscription-pilot/extractor-a.jsonl').read_text().splitlines():
            row=json.loads(line);n+=put(byid[row['source_id']],row['units'],'pilot-extractor-a')
        print(json.dumps({'imported':n,**status()}));return
    if a.partition is None:ap.error('partition required')
    if a.mode=='show':
        rows=[]
        for i,s in enumerate(ss):
            if partition(i)==a.partition and not (WORK/'primary'/(s['source_id']+'.json')).exists():
                rows.append({'index':i,'question':s['question'],'text':s['text']})
                if len(rows)>=a.count:break
        print(json.dumps(rows,ensure_ascii=False));return
    batch=json.load(sys.stdin);n=0
    for item in batch:
        i=item['index']
        if not isinstance(i,int) or not 0<=i<len(ss) or partition(i)!=a.partition:raise ValueError('Wrong partition/index')
        units=[]
        for u in item['units']:
            if isinstance(u,list):
                if len(u)!=6:raise ValueError('Expected six unit values')
                u=dict(zip(['stance','reason','kind','attribution','evidence','factual_premises'],u))
            units.append(u)
        n+=put(i,units,'full-extractor-partition-'+str(a.partition))
    print(json.dumps({'new_records':n,**status()}))
if __name__=='__main__':main()
