#!/usr/bin/env python3
"""Remote review queue and effective-unit assembly; no inference or API calls."""
import argparse,hashlib,json,os,sys
from pathlib import Path
from subscription_work import ROOT,WORK,sources
from prepare_followup import parse_units

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def review_ids():
    expanded=WORK/'full-audit-source-ids.json'
    full=load(expanded) if expanded.exists() else load(ROOT/'prepared/all_three_seeds-audit-source-ids.json')
    return set(full)
def ready():
    byid={s['source_id']:s for s in sources()}
    return [(sid,byid[sid],WORK/'primary'/(sid+'.json')) for sid in sorted(review_ids()) if (WORK/'primary'/(sid+'.json')).exists()]
def write_review(row,reviewer="root-native-review"):
    sid=row['source_id'];source=next(s for s in sources() if s['source_id']==sid);primary=WORK/'primary'/(sid+'.json')
    if sid not in review_ids() or not primary.exists():raise ValueError('Not a ready scheduled audit source')
    if set(row)!={'source_id','primary_sha256','decision','units','issues'}:raise ValueError('Audit fields differ')
    if row['primary_sha256']!=sha(primary):raise ValueError('Stale primary annotation')
    if row['decision'] not in ['accept','revise','uncertain']:raise ValueError('Invalid review decision')
    if not isinstance(row['issues'],list) or not all(isinstance(x,str) for x in row['issues']):raise ValueError('Issues must be strings')
    units=[]
    for u in row['units']:
        if isinstance(u,list):
            if len(u)!=6:raise ValueError('Expected six reviewed unit fields')
            u=dict(zip(['stance','reason','kind','attribution','evidence','factual_premises'],u))
        units.append(u)
    if parse_units({'units':units},source['text']) is None:raise ValueError('Invalid reviewed units/evidence')
    original=load(primary)['units']
    if row['decision']=='accept' and units!=original:raise ValueError('Accept cannot silently change units')
    if row['decision']!='accept' and not row['issues']:raise ValueError('Changes/uncertainty need explanation')
    row={**row,'units':units,'annotation_source':'native_codex_separate_context_review','human_label':False,'reviewer':reviewer}
    d=WORK/'audit';d.mkdir(exist_ok=True);p=d/(sid+'.json')
    if p.exists():
        if load(p)!=row:raise ValueError('Audit overwrite forbidden')
        return False
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(row,f,ensure_ascii=False);f.write('\n')
    return True

def effective_records(require_audit=True):
    for source in sources():
        sid=source['source_id'];p=WORK/'primary'/(sid+'.json')
        if not p.exists():continue
        primary=load(p);units=primary['units'];review=WORK/'audit'/(sid+'.json');state='not_selected_for_audit'
        if sid in review_ids():
            if not review.exists():
                if require_audit:continue
                state='audit_pending'
            else:
                audit=load(review)
                if audit['primary_sha256']!=sha(p):raise ValueError('Stale review')
                state=audit['decision']
                if state=='revise':units=audit['units']
                # Uncertain source stays explicitly uncertain, never a validated addition.
        for index,u in enumerate(units):
            uid=hashlib.sha256(json.dumps([sid,index,u],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            yield {'unit_id':uid,'source_id':sid,'issue_sha256':source['issue_sha256'],'question':source['question'],'unit':u,'extraction_audit_state':state}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['show','save','status','assemble']);ap.add_argument('--partition',type=int,choices=[0,1,2],default=0);ap.add_argument('--count',type=int,default=8);ap.add_argument('--allow-pending',action='store_true');ap.add_argument('--reviewer',default='root-native-review');a=ap.parse_args()
    (WORK/'audit').mkdir(exist_ok=True)
    if a.mode=='show':
        result=[]
        origins={x['source_id']:x['origins'] for x in map(json.loads,(ROOT/'prepared/source-provenance.jsonl').read_text().splitlines())}
        ordered=sorted(ready(),key=lambda x:(not any(m['source_type']=='participant' for m in origins[x[0]]),x[0]))
        for i,(sid,s,p) in enumerate(ordered):
            # Partition on the full scheduled source order, not completion order.
            if sorted(review_ids()).index(sid)%3!=a.partition or (WORK/'audit'/(sid+'.json')).exists():continue
            result.append({'source_id':sid,'question':s['question'],'text':s['text'],'primary_sha256':sha(p),'primary_units':load(p)['units']})
            if len(result)>=a.count:break
        print(json.dumps(result,ensure_ascii=False));return
    if a.mode=='save':
        rows=json.load(sys.stdin);n=sum(write_review(row,a.reviewer) for row in rows);print(json.dumps({'saved':n}));return
    if a.mode=='status':
        print(json.dumps({'planned_audits':len(review_ids()),'ready':len(ready()),'completed_audits':len(list((WORK/'audit').glob('*.json')))}));return
    records=list(effective_records(not a.allow_pending));p=WORK/('effective-units-partial.jsonl' if a.allow_pending else 'effective-units.jsonl')
    p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in records));print(json.dumps({'assembled_units':len(records),'file':str(p),'incomplete':len(list((WORK/'primary').glob('*.json')))!=len(sources()) or len(list((WORK/'audit').glob('*.json')))!=len(review_ids())}))
if __name__=='__main__':main()
