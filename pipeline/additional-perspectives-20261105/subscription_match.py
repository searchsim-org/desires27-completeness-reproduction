#!/usr/bin/env python3
"""Native semantic matching packets; scheduling and validation only."""
import argparse,hashlib,json,os,sys
from collections import defaultdict
from pathlib import Path
from subscription_work import ROOT,WORK,sources
from subscription_review import effective_records,review_ids
from perspective_atoms import project

def load(p):return json.loads(p.read_text())
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def prepare():
    ss=sources();primary=list((WORK/'primary').glob('*.json'));audit=list((WORK/'audit').glob('*.json'));banks=list((WORK/'human-catalogue-reviewed').glob('*.json'))
    if len(primary)!=len(ss) or len(audit)!=len(review_ids()) or len(banks)!=5:raise RuntimeError('Extraction/audit/human catalogue must finish first')
    origins={x['source_id']:x['origins'] for x in map(json.loads,(ROOT/'prepared/source-provenance.jsonl').read_text().splitlines())}
    agent={sid for sid,meta in origins.items() if any(m['source_type']=='agent' for m in meta)};human={sid for sid,meta in origins.items() if any(m['source_type']=='participant' for m in meta)}
    atoms=[]
    source_texts={s['source_id']:s['text'] for s in ss}
    for record in effective_records():
        if record['source_id'] in agent:
            for atom in project(record):atoms.append({**atom,'source_text':source_texts[record['source_id']]})
    controls=[]
    for bankpath in sorted(banks):
        bank=load(bankpath);issue=bank['issue_sha256'];g=next(g for g in bank['groups'] if g['uncertainty']=='clear')
        for role,attribution in [('identity','speaker'),('attributed_identity','other')]:
            aid=hashlib.sha256(('control-v1|'+issue+'|'+role).encode()).hexdigest()
            atoms.append({'atom_id':aid,'source_id':'synthetic-control-'+aid,'issue_sha256':issue,'question':bank['question'],'axis':g['axis'],'stance':g['stance'],'reason':g['reason'],'evidence':[g['stance']+(' because '+g['reason'] if g['reason'] else '')],'factual_premises':[],'attribution':attribution,'extraction_audit_state':'accept','source_text':(('Some people argue: ' if attribution=='other' else '')+g['stance']+(' because '+g['reason'] if g['reason'] else '')+('. I disagree.' if attribution=='other' else '.'))})
            controls.append({'atom_id':aid,'expected_panel_status':'present','required_covered_group_id':g['group_id'],'control':role})
        aid=hashlib.sha256(('control-v1|'+issue+'|irrelevant').encode()).hexdigest()
        atoms.append({'atom_id':aid,'source_id':'synthetic-control-'+aid,'issue_sha256':issue,'question':bank['question'],'axis':'position','stance':'I prefer violet triangular teacups','reason':'','evidence':['I prefer violet triangular teacups'],'factual_premises':[],'attribution':'speaker','extraction_audit_state':'accept','source_text':'I prefer violet triangular teacups.'})
        controls.append({'atom_id':aid,'expected_relevant':'no','required_no_coverage':True,'control':'irrelevant_position'})
    atoms=sorted(atoms,key=lambda x:x['atom_id']);out=WORK/'match-packets';out.mkdir(exist_ok=False)
    (WORK/'matching-control-keys.json').write_text(json.dumps(controls,indent=2)+'\n')
    for i,atom in enumerate(atoms):
        atom['index']=i
        if any(e not in atom['source_text'] for e in atom['evidence']):raise ValueError('Query evidence is not in source text')
    for issue in sorted({a['issue_sha256'] for a in atoms}):
        bank=load(WORK/'human-catalogue-reviewed'/(issue+'.json'));selected=[a for a in atoms if a['issue_sha256']==issue]
        humantexts=[{'index':i,'text':s['text'],'source_id':s['source_id']} for i,s in enumerate(sorted([s for s in ss if s['source_id'] in human and s['issue_sha256']==issue],key=lambda x:x['source_id']))]
        packet={'issue_sha256':issue,'question':bank['question'],'human_groups':[{**g,'index':i} for i,g in enumerate(bank['groups'])],'participant_texts':humantexts,'query_atoms':selected,'human_catalogue_sha256':h(WORK/'human-catalogue-reviewed'/(issue+'.json'))}
        (out/(issue+'.json')).write_text(json.dumps(packet,ensure_ascii=False)+'\n')
    summary={'query_atoms':len(atoms),'judge_passes':['a','b'],'issues':5,'source_atoms_not_yet_semantically_matched':True};(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');return summary

def paths():return sorted(p for p in (WORK/'match-packets').glob('*.json') if p.stem!='summary')
def status():
    packets=[load(p) for p in paths()];n=sum(len(p['query_atoms']) for p in packets)
    return {'planned_atoms_per_judge':n,'judges':{j:len(list((WORK/'matches'/j).glob('*.json'))) for j in ['a','b']},'external_API_calls':0}

def validate(row,packet):
    required={'index','covers','unclear_covers','panel_contains','panel_status','panel_evidence','relevant','factual_review','grounded','complete','considered_group_count','notes'}
    if set(row)!=required:raise ValueError('Match fields differ')
    byidx={a['index']:a for a in packet['query_atoms']};q=byidx.get(row['index'])
    if q is None:raise ValueError('Unknown query')
    if row['grounded'] not in ['yes','no','unclear']:raise ValueError('Invalid grounding state')
    if row['grounded']!='yes' and row['covers']:raise ValueError('Ungrounded/uncertain atom cannot establish definite coverage')
    if row['panel_status'] not in ['present','absent','unclear'] or row['relevant'] not in ['yes','no','unclear'] or row['factual_review'] not in ['not_required','needs_verification','unclear']:raise ValueError('Invalid semantic state')
    if row['complete'] is not True or row['considered_group_count']!=len(packet['human_groups']):raise ValueError('Incomplete group frame; remaining groups cannot become implicit negatives')
    gs=packet['human_groups'];human={s['index']:s['text'] for s in packet['participant_texts']}
    for field in ['covers','unclear_covers','panel_contains']:
        if not isinstance(row[field],list) or len(set(row[field]))!=len(row[field]):raise ValueError('Invalid group membership')
        for i in row[field]:
            if not isinstance(i,int) or not 0<=i<len(gs):raise ValueError('Unknown human group')
            # Axis records discourse role; native judgment decides actual semantic coverage.
    if set(row['covers'])&set(row['unclear_covers']):raise ValueError('Hit cannot also be uncertain')
    if not isinstance(row['notes'],str) or not isinstance(row['panel_evidence'],list):raise ValueError('Invalid notes/evidence')
    for e in row['panel_evidence']:
        if set(e)!={'source_index','quote'} or e['source_index'] not in human or not isinstance(e['quote'],str) or not e['quote'] or e['quote'] not in human[e['source_index']]:raise ValueError('Invented or incorrect panel quotation')
    if row['panel_status']=='present' and not row['panel_evidence']:raise ValueError('Existing idea needs original participant evidence')
    if q['factual_premises'] and row['factual_review']=='not_required' and not row['notes'].strip():raise ValueError('Dismissing flagged empirical premises requires an explanation')
    if row['panel_status']=='absent' and (row['panel_contains'] or row['panel_evidence']):raise ValueError('Absence contradicts recorded existing idea')
    return q

def put(row,packet,judge,reviewer):
    q=validate(row,packet);record={**row,'atom_id':q['atom_id'],'source_id':q['source_id'],'issue_sha256':packet['issue_sha256'],'judge':judge,'reviewer':reviewer,'annotation_source':'native_codex_semantic_match','semantic_rule':'role-aware-v2','human_label':False}
    d=WORK/'matches'/judge;d.mkdir(parents=True,exist_ok=True);p=d/(q['atom_id']+'.json')
    if p.exists():
        if load(p)!=record:raise ValueError('Existing judgment overwrite forbidden')
        return False
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(record,f,ensure_ascii=False);f.write('\n')
    return True

def main():
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['prepare','show','save','status']);ap.add_argument('--judge',choices=['a','b']);ap.add_argument('--partition',type=int,choices=[0,1,2],default=0);ap.add_argument('--count',type=int,default=20);ap.add_argument('--context-only',action='store_true');ap.add_argument('--queries-only',action='store_true');ap.add_argument('--reviewer',default='native-separate-context');a=ap.parse_args()
    if a.mode=='prepare':print(json.dumps(prepare()));return
    if a.mode=='status':print(json.dumps(status()));return
    if not a.judge:ap.error('judge required')
    if a.mode=='show':
        for p in paths():
            packet=load(p);qs=[q for q in packet['query_atoms'] if q['index']%3==a.partition and not (WORK/'matches'/a.judge/(q['atom_id']+'.json')).exists()]
            if not qs:continue
            output={'issue_sha256':packet['issue_sha256'],'question':packet['question'],'human_groups':[{k:v for k,v in g.items() if k in ['index','axis','stance','reason','uncertainty']} for g in packet['human_groups']],'participant_texts':[{k:v for k,v in s.items() if k in ['index','text']} for s in packet['participant_texts']],'query_atoms':[{k:v for k,v in q.items() if k in ['index','axis','stance','reason','evidence','factual_premises','attribution','extraction_audit_state','source_text']} for q in qs[:a.count]]}
            if a.context_only:output.pop('query_atoms')
            if a.queries_only:
                output.pop('human_groups');output.pop('participant_texts')
            print(json.dumps(output,ensure_ascii=False));return
        print('[]');return
    rows=json.load(sys.stdin);packets=[load(p) for p in paths()];n=0
    for row in rows:
        if isinstance(row,list):
            fields=['index','covers','unclear_covers','panel_contains','panel_status','panel_evidence','relevant','factual_review','grounded','complete','considered_group_count','notes']
            if len(row)!=len(fields):raise ValueError('Expected twelve compact judgment fields')
            row=dict(zip(fields,row))
        if row['index']%3!=a.partition:raise ValueError('Wrong matching partition')
        packet=next(p for p in packets if any(q['index']==row['index'] for q in p['query_atoms']));n+=put(row,packet,a.judge,a.reviewer)
    print(json.dumps({'saved':n,**status()}))
if __name__=='__main__':main()
