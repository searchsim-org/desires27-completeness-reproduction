#!/usr/bin/env python3
"""Native-GPT-only queues for immutable human extraction, review and grouping.

This is not an inference client. `show` exposes only scheduled human source text
in model context. Saving validates provenance/schema, never semantic truth.
"""
from study_prompts import prompt as _prompt
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import platform
import sys

UNIT_FIELDS={'stance','reason','kind','attribution','evidence','factual_premises'}
EXTRACTION_RUBRIC=_prompt('full-rq-execution-20261105-v1__reference-construction', 'native_reference_queue.17.18')
GROUP_RUBRIC=_prompt('full-rq-execution-20261105-v1__reference-construction', 'native_reference_queue.18.13')


def load(path):return json.loads(path.read_text())
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def identity(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def validate_units(units,text):
    if not isinstance(units,list):raise ValueError('Units must be an explicit list')
    result=[]
    for u in units:
        if isinstance(u,list):
            if len(u)!=6:raise ValueError('Expected six unit fields')
            u=dict(zip(['stance','reason','kind','attribution','evidence','factual_premises'],u))
        if not isinstance(u,dict) or set(u)!=UNIT_FIELDS:raise ValueError('Unit schema differs')
        if not all(isinstance(u[k],str) for k in ['stance','reason','kind','attribution']):raise ValueError('Invalid unit text fields')
        if u['kind'] not in ['stance_reason','stance_only','consideration_only'] or u['attribution'] not in ['speaker','other','unclear']:
            raise ValueError('Invalid unit kind/attribution')
        if u['kind']=='stance_reason' and not(u['stance'] and u['reason']):raise ValueError('Missing stance/reason')
        if u['kind']=='stance_only' and (not u['stance'] or u['reason']):raise ValueError('Invalid stance-only unit')
        if u['kind']=='consideration_only' and (u['stance'] or not u['reason']):raise ValueError('Invalid consideration-only unit')
        if not isinstance(u['evidence'],list) or not u['evidence'] or not isinstance(u['factual_premises'],list):raise ValueError('Evidence and premise arrays required')
        if any(not isinstance(q,str) or not q or q not in text for q in u['evidence']+u['factual_premises']):raise ValueError('Nonverbatim source quotation')
        result.append(u)
    return result


def immutable(path,record):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if load(path)!=record:raise ValueError('Existing semantic record overwrite forbidden')
        return False
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(record,f,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())
    return True


def sources(root):
    prepared=root/'prepared';summary=load(prepared/'preparation-summary.json')
    for filename in ['sources.jsonl','extraction-packet-index.jsonl','source-provenance.jsonl']:
        if digest(prepared/filename)!=summary['prepared_files_sha256'][filename]:raise ValueError('Frozen prepared source/index changed')
    byid={r['source_id']:r for r in map(json.loads,(prepared/'sources.jsonl').read_text().splitlines())}
    order=[json.loads(s) for s in (prepared/'extraction-packet-index.jsonl').read_text().splitlines()]
    for row in order:
        if byid[row['source_id']]['source_state']!='extractable':raise ValueError('Blank/missing text cannot enter extraction')
    return byid,order


def stage_complete(root,stage,order):
    expected={r['source_id'] for r in order};present={p.stem for p in (root/'native'/stage).glob('*.json')}
    if present!=expected:raise ValueError(f'Complete {stage} frame required; missing={len(expected-present)},extra={len(present-expected)}')


def show_sources(root,stage,partition,count):
    byid,order=sources(root)
    if stage=='audit':stage_complete(root,'primary',order)
    output=[]
    for row in order:
        if row['partition']!=partition or (root/'native'/stage/(row['source_id']+'.json')).exists():continue
        s=byid[row['source_id']]
        item={k:s[k] for k in ['source_id','issue_sha256','question','text']};item['index']=row['index']
        if stage=='audit':
            p=root/'native/primary'/(s['source_id']+'.json')
            item.update(primary_sha256=digest(p),primary_units=load(p)['units'],
                        primary_empty_extraction_reason=load(p)['empty_extraction_reason'])
        output.append(item)
        if len(output)>=count:break
    return {'rubric':EXTRACTION_RUBRIC,'stage':stage,'sources':output}


def save_sources(root,stage,partition,rows,reviewer):
    byid,order=sources(root);byindex={r['index']:r for r in order};planned={r['source_id'] for r in order}
    if stage=='audit':stage_complete(root,'primary',order)
    saved=0
    for row in rows:
        sid=row.get('source_id')
        if sid is None:
            index=row.get('index')
            if index not in byindex:raise ValueError('Unknown source index')
            sid=byindex[index]['source_id']
        selected=next((r for r in order if r['source_id']==sid),None)
        if sid not in planned or selected['partition']!=partition:raise ValueError('Wrong source partition')
        if 'index' in row and row['index']!=selected['index']:raise ValueError('Index/source identity mismatch')
        units=validate_units(row['units'],byid[sid]['text'])
        reason=row.get('empty_extraction_reason','')
        if not isinstance(reason,str) or (not units and not reason.strip()):raise ValueError('Empty extraction needs explicit explanation')
        record={'source_id':sid,'index':selected['index'],'units':units,
                'empty_extraction_reason':reason,'reviewer':reviewer,'human_label':False,
                'annotation_source':'native_GPT_subscription_context',
                'source_sha256':identity([byid[sid]['question'],byid[sid]['text']])}
        if stage=='audit':
            p=root/'native/primary'/(sid+'.json');primary=load(p)
            if row.get('primary_sha256')!=digest(p):raise ValueError('Stale primary draft')
            if row.get('decision') not in ['accept','revise','uncertain']:raise ValueError('Unknown audit decision')
            if not isinstance(row.get('issues'),list) or not all(isinstance(i,str) for i in row['issues']):raise ValueError('Audit issues must be strings')
            if row['decision']=='accept' and units!=primary['units']:raise ValueError('Accept cannot change units')
            if row['decision']!='accept' and not row['issues']:raise ValueError('Revision/uncertainty requires rationale')
            record.update(primary_sha256=row['primary_sha256'],decision=row['decision'],issues=row['issues'])
        saved+=immutable(root/'native'/stage/(sid+'.json'),record)
    return {'saved':saved,'stage':stage,'semantic_validity_automatically_certified':False}


def atoms_for_source(source,primary,audit):
    if audit['source_id']!=source['source_id'] or primary['source_id']!=source['source_id']:
        raise ValueError('Source/extraction identity mismatch')
    # Match the original five-bank rule: uncertain reviews retain the original
    # units, explicitly flagged, instead of promoting an unvalidated correction.
    units=audit['units'] if audit['decision']=='revise' else primary['units']
    atoms=[]
    for i,u in enumerate(units):
        uid=identity([source['source_id'],i,u]);parts=[]
        if u['stance']:parts.append({'axis':'position','stance':u['stance'],'reason':''})
        if u['reason']:parts.append({'axis':'consideration','stance':u['stance'],'reason':u['reason']})
        for part in parts:
            aid=identity([uid,part])
            atoms.append({'atom_id':aid,'parent_unit_id':uid,'source_id':source['source_id'],
                          'issue_sha256':source['issue_sha256'],'question':source['question'],
                          **part,'evidence':u['evidence'],'factual_premises':u['factual_premises'],
                          'attribution':u['attribution'],'extraction_audit_state':audit['decision']})
    return atoms


def prepare_catalogues(root):
    byid,order=sources(root)
    for stage in ['primary','audit']:stage_complete(root,stage,order)
    byissue=defaultdict(list);texts=defaultdict(list)
    for row in order:
        sid=row['source_id'];s=byid[sid];p=root/'native/primary'/(sid+'.json');a=load(root/'native/audit'/(sid+'.json'))
        if a['primary_sha256']!=digest(p):raise ValueError('Stale source audit')
        byissue[s['issue_sha256']].extend(atoms_for_source(s,load(p),a))
        texts[s['issue_sha256']].append({'source_id':sid,'text':s['text'],'extraction_audit_state':a['decision']})
    if len(texts)!=55:raise ValueError('All55 human-source issues required')
    directory=root/'native/catalogue-packets';directory.mkdir(parents=True,exist_ok=False)
    for issue in sorted(texts):
        atoms=sorted(byissue[issue],key=lambda x:x['atom_id'])
        if not atoms:raise ValueError('Issue has no extracted reference units; cannot silently create zero completeness')
        immutable(directory/(issue+'.json'),{'issue_sha256':issue,'question':atoms[0]['question'],
                     'atoms':[{**a,'index':i} for i,a in enumerate(atoms)],
                     'participant_texts':sorted(texts[issue],key=lambda x:x['source_id'])})
    return {'issues':55,'human_atoms':sum(map(len,byissue.values())),
            'native_semantic_groups_created':0,'all_sources_audited':True}


def validate_groups(groups,atoms):
    if not isinstance(groups,list) or not groups:raise ValueError('Nonempty group list required')
    seen=set();byindex={a['index']:a for a in atoms}
    for g in groups:
        if set(g)!={'axis','stance','reason','members','uncertainty','notes'}:raise ValueError('Group schema differs')
        if g['axis'] not in ['position','consideration'] or g['uncertainty'] not in ['clear','ambiguous']:raise ValueError('Invalid group axis/uncertainty')
        if not all(isinstance(g[k],str) for k in ['stance','reason','notes']):raise ValueError('Group text fields required')
        if g['axis']=='position' and (not g['stance'] or g['reason']):raise ValueError('Position group requires stance only')
        if g['axis']=='consideration' and not g['reason']:raise ValueError('Consideration group needs reason')
        if not isinstance(g['members'],list) or not g['members']:raise ValueError('Empty semantic group')
        for i in g['members']:
            if not isinstance(i,int) or isinstance(i,bool) or i not in byindex or i in seen or byindex[i]['axis']!=g['axis']:raise ValueError('Duplicate/unknown/cross-axis membership')
            seen.add(i)
        if g['uncertainty']=='clear' and all(byindex[i]['extraction_audit_state']=='uncertain' for i in g['members']):
            raise ValueError('Uncertain-only source support cannot establish a clear group')
    if seen!=set(byindex):raise ValueError('All atoms must enter a group exactlyonce')


def show_catalogue(root,issue,reviewed):
    p=root/'native/catalogue-packets'/(issue+'.json');packet=load(p)
    result={'rubric':GROUP_RUBRIC,**packet,'packet_sha256':digest(p)}
    if reviewed:
        prior=root/'native/human-catalogue'/(issue+'.json')
        result.update(prior_groups=load(prior)['groups'],prior_catalogue_sha256=digest(prior))
    return result


def save_catalogue(root,issue,groups,reviewer,reviewed):
    p=root/'native/catalogue-packets'/(issue+'.json');packet=load(p);validate_groups(groups,packet['atoms'])
    origins={r['source_id']:r['origins'] for r in map(json.loads,(root/'prepared/source-provenance.jsonl').read_text().splitlines())}
    rows=[]
    for g in groups:
        aids=sorted(packet['atoms'][i]['atom_id'] for i in g['members'])
        participants=sorted({o['participant_record_id'] for i in g['members']
                            for o in origins[packet['atoms'][i]['source_id']]})
        rows.append({**g,'group_id':identity([issue,g['axis'],g['stance'],g['reason'],aids]),
                     'member_atom_ids':aids,'participant_record_ids':participants,
                     'participant_expression_frequency':len(participants)})
    record={'issue_sha256':issue,'question':packet['question'],'groups':rows,
            'packet_sha256':digest(p),'reviewer':reviewer,'human_validated':False,
            'annotation_source':'native_GPT_human_only_semantic_catalogue',
            'frequency_interpretation':_prompt('full-rq-execution-20261105-v1__reference-construction', 'native_reference_queue.203.39')}
    if reviewed:
        prior=root/'native/human-catalogue'/(issue+'.json')
        record.update(prior_catalogue_sha256=digest(prior),independent_alias_audit_complete=True)
    directory='human-catalogue-reviewed' if reviewed else 'human-catalogue'
    saved=immutable(root/'native'/directory/(issue+'.json'),record)
    return {'saved':saved,'groups':len(rows),'atoms':len(packet['atoms'])}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['show','save','status','prepare-catalogues'])
    p.add_argument('--root',type=Path,required=True);p.add_argument('--stage',choices=['primary','audit','catalogue','catalogue-review'],default='primary')
    p.add_argument('--partition',type=int,choices=[0,1,2],default=0);p.add_argument('--count',type=int,default=12)
    p.add_argument('--issue');p.add_argument('--reviewer',default='native-separate-context')
    a=p.parse_args()
    if platform.system()=='Darwin':p.error('Human-source queue processing must remain remote')
    if a.mode=='status':
        _,order=sources(a.root)
        print(json.dumps({'planned_human_sources':len(order),'primary':len(list((a.root/'native/primary').glob('*.json'))),
                          'audit':len(list((a.root/'native/audit').glob('*.json'))),
                          'catalogues':len(list((a.root/'native/human-catalogue').glob('*.json'))),
                          'reviewed_catalogues':len(list((a.root/'native/human-catalogue-reviewed').glob('*.json'))),
                          'paid_inference_API_calls':0}))
    elif a.mode=='prepare-catalogues':print(json.dumps(prepare_catalogues(a.root)))
    elif a.stage in ['primary','audit']:
        if a.mode=='show':print(json.dumps(show_sources(a.root,a.stage,a.partition,a.count),ensure_ascii=False))
        else:print(json.dumps(save_sources(a.root,a.stage,a.partition,json.load(sys.stdin),a.reviewer)))
    else:
        if not a.issue:p.error('Issue hash required for human catalogue work')
        if a.mode=='show':print(json.dumps(show_catalogue(a.root,a.issue,a.stage=='catalogue-review'),ensure_ascii=False))
        else:print(json.dumps(save_catalogue(a.root,a.issue,json.load(sys.stdin),a.reviewer,a.stage=='catalogue-review')))
