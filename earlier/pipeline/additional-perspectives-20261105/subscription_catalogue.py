#!/usr/bin/env python3
"""Human-only semantic catalogue packets. Native agents provide all grouping judgments."""
import argparse,hashlib,json,os,sys
from collections import defaultdict
from pathlib import Path
from subscription_work import ROOT,WORK,sources
from subscription_review import effective_records,review_ids
from perspective_atoms import project

def h(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def load(p):return json.loads(p.read_text())
def origins():return {x['source_id']:x['origins'] for x in map(json.loads,(ROOT/'prepared/source-provenance.jsonl').read_text().splitlines())}

def validate_groups(groups,atoms):
    seen=set();byindex={x['index']:x for x in atoms}
    if not isinstance(groups,list) or not groups:raise ValueError('Nonempty group list required')
    for g in groups:
        if set(g)!={'axis','stance','reason','members','uncertainty','notes'}:raise ValueError('Group schema differs')
        if g['axis'] not in ['position','consideration'] or g['uncertainty'] not in ['clear','ambiguous']:raise ValueError('Group state invalid')
        if not all(isinstance(g[k],str) for k in ['stance','reason','notes']):raise ValueError('Group descriptions must be strings')
        if g['axis']=='position' and (not g['stance'] or g['reason']):raise ValueError('Position atom must contain stance only')
        if g['axis']=='consideration' and not g['reason']:raise ValueError('Consideration requires material reason')
        if not isinstance(g['members'],list) or not g['members']:raise ValueError('Empty group')
        for i in g['members']:
            if not isinstance(i,int) or i not in byindex or i in seen:raise ValueError('Unknown or duplicate atom membership')
            if byindex[i]['axis']!=g['axis']:raise ValueError('Cannot merge position with consideration')
            seen.add(i)
    if seen!=set(byindex):raise ValueError('Missing atoms; do not discard unusual participant views')
    return True

def prepare():
    provenance=origins();human={sid for sid,meta in provenance.items() if any(m['source_type']=='participant' for m in meta)}
    missing_primary=[sid for sid in human if not (WORK/'primary'/(sid+'.json')).exists()];missing_audit=[sid for sid in human if not (WORK/'audit'/(sid+'.json')).exists()]
    if missing_primary or missing_audit:raise RuntimeError(json.dumps({'human_primary_pending':len(missing_primary),'human_audit_pending':len(missing_audit)}))
    ss={s['source_id']:s for s in sources()};byissue=defaultdict(list)
    for record in effective_records():
        if record['source_id'] not in human:continue
        for atom in project(record):byissue[atom['issue_sha256']].append(atom)
    out=WORK/'catalogue-packets';out.mkdir(exist_ok=False)
    for issue,atoms in sorted(byissue.items()):
        atoms=sorted(atoms,key=lambda x:x['atom_id']);packet={'issue_sha256':issue,'question':atoms[0]['question'],'atoms':[{**a,'index':i} for i,a in enumerate(atoms)],'participant_texts':[{'source_id':sid,'text':s['text']} for sid,s in sorted(ss.items()) if sid in human and s['issue_sha256']==issue]}
        (out/(issue+'.json')).write_text(json.dumps(packet,ensure_ascii=False)+'\n')
    summary={'issues':len(byissue),'human_sources':len(human),'human_atoms':sum(map(len,byissue.values())),'native_semantic_groups_not_yet_assigned':True};(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');return summary

def save(issue,groups):
    p=WORK/'catalogue-packets'/(issue+'.json');packet=load(p);validate_groups(groups,packet['atoms']);out=WORK/'human-catalogue';out.mkdir(exist_ok=True)
    rows=[]
    for g in groups:
        ids=sorted(packet['atoms'][i]['atom_id'] for i in g['members']);gid=h([issue,g['axis'],g['stance'],g['reason'],ids]);rows.append({**g,'group_id':gid,'member_atom_ids':ids})
    record={'issue_sha256':issue,'question':packet['question'],'groups':rows,'packet_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'annotation_source':'native_codex_human_only_catalogue','human_validated':False}
    dest=out/(issue+'.json')
    if dest.exists():raise RuntimeError('Catalogue overwrite forbidden; corrections require a separate version')
    with dest.open('x') as f:json.dump(record,f,ensure_ascii=False);f.write('\n')
    return {'issue_sha256':issue,'groups':len(rows),'atoms':len(packet['atoms'])}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['prepare','show','save','status']);ap.add_argument('--issue');a=ap.parse_args()
    if a.mode=='prepare':print(json.dumps(prepare()));return
    if a.mode=='status':print(json.dumps({'catalogue_packets':len([p for p in (WORK/'catalogue-packets').glob('*.json') if p.stem!='summary']),'catalogues_saved':len(list((WORK/'human-catalogue').glob('*.json')))}));return
    if not a.issue:ap.error('issue required')
    if a.mode=='show':
        p=load(WORK/'catalogue-packets'/(a.issue+'.json'));out={'issue_sha256':p['issue_sha256'],'question':p['question'],'atoms':[{k:v for k,v in x.items() if k in ['index','axis','stance','reason','evidence','extraction_audit_state']} for x in p['atoms']],'participant_texts':p['participant_texts']};print(json.dumps(out,ensure_ascii=False));return
    print(json.dumps(save(a.issue,json.load(sys.stdin))))
if __name__=='__main__':main()
