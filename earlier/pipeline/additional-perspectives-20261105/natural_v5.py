#!/usr/bin/env python3
"""Remote native-source audit preparation/recording; no semantic labeling."""
from study_prompts import prompt as _prompt
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import random
import secrets
import sys

BASE=Path('__COMPLETENESS_ARCHIVE__/matching-validation-20261105-v5')
NATURAL=BASE/'natural-development'
SUPPLEMENT=_prompt('additional-perspectives-20261105', 'natural_v5.15.11')


def load(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def digest(obj):return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x') as f:json.dump(obj,f,ensure_ascii=False);f.write('\n')


def instrument():
    sys.path.insert(0,str(BASE/'validation_v5'))
    import controls
    return controls


def target_text(target):
    if target['axis']=='position':return target['stance']
    if target['axis']!='consideration':raise ValueError('Unknown axis')
    if not target['stance']:return target['reason']
    # The complete typed target includes the context, so identity on a bare
    # reason cannot silently bypass a materially incompatible context.
    return json.dumps({'supporting_consideration':target['reason'],
                       'stance_context':target['stance']},ensure_ascii=False)


def prepare():
    g=load(BASE/'private/gate.json')
    if g.get('accepted') is not True:raise ValueError('Synthetic gate closed')
    src=NATURAL/'blinded-items.jsonl'
    if sha(src)!='c7701d48ae13edbf8fb7830f23e3067bb40e57a8e6fca4ad755a917447fe418c':
        raise ValueError('Fixed natural sample changed')
    items=[json.loads(s) for s in src.read_text().splitlines()]
    if len(items)!=120:raise ValueError('Full fixed sample required')
    rubric=(BASE/'validation_v5/rubric.md').read_text()+'\n\n'+SUPPLEMENT
    for judge in ['a','b']:
        run=secrets.token_hex(16);order=list(items);random.SystemRandom().shuffle(order);mapping=[]
        for item in order:
            pid=secrets.token_hex(16)
            packet={'schema':'expression-judge-v5-natural','run_id':run,'packet_id':pid,
                    'rubric':rubric,'question':item['question'],'target_reference':item['target'],
                    'target':target_text(item['target']),'source':item['source']}
            write(NATURAL/('public-'+judge)/(pid+'.json'),packet)
            mapping.append({'packet_id':pid,'packet_sha256':digest(packet),'item_id':item['item_id']})
        write(NATURAL/('map-'+judge+'.json'),{'run_id':run,'packets':mapping})
    write(NATURAL/'protocol-before-judging.json',{
        'sample_sha256':sha(src),'core_rubric_sha256':sha(BASE/'validation_v5/rubric.md'),
        'supplement':SUPPLEMENT,'helper_sha256':sha(Path(__file__)),
        'sample_slots':120,'native_contexts':2,'no_paid_APIs':True,
        'source_critic':'One bounded review of all 120 source pairs and both new decisions; model/condition/old labels hidden.',
        'readiness_rule':'All pairs recorded twice with verbatim evidence, source review complete, uncertainty retained. A common clear rule violation recurring across at least two sampled cells prevents clearing untouched outcomes.',
        'agreement_is_not_accuracy':True,'no_accuracy_threshold_claimed':True,
        'untouched_outcomes_cleared':False})
    return {'items':120,'runs':2,'rubric_attached':True,'untouched_outcomes_cleared':False}


def save(judge,packet_path,response_path):
    from types import SimpleNamespace
    if judge not in ['a','b']:raise ValueError('Invalid judge')
    return instrument().save(SimpleNamespace(packet=str(packet_path),response=str(response_path),
             judge_label='native-codex-inherited; snapshot-unavailable; natural-v5-'+judge,
             raw_dir=str(NATURAL/('raw-'+judge)),output_dir=str(NATURAL/('decisions-'+judge))))


def summary():
    ctl=instrument();byjudge={};logs={}
    for judge in ['a','b']:
        mapping=load(NATURAL/('map-'+judge+'.json'));d=NATURAL/('decisions-'+judge)
        if {p.stem for p in d.glob('*.json')}!={k['packet_id'] for k in mapping['packets']}:
            raise ValueError('Missing or extra natural decisions')
        log=load(NATURAL/('run-'+judge+'.json'));logs[judge]=log
        for flag in ['fresh_context','no_key_access','no_feedback','no_retries','native_subscription','no_paid_api']:
            if log.get(flag) is not True:raise ValueError('Missing native context attestation')
        byitem={}
        for key in mapping['packets']:
            record=load(d/(key['packet_id']+'.json'));p=record['packet'];r=record['response']
            if digest(p)!=key['packet_sha256'] or p['run_id']!=mapping['run_id']:
                raise ValueError('Packet binding changed')
            if r['context_id']!=log['context_id']:raise ValueError('Pass context changed')
            if ctl.derive(p,r)!=record['derived']:raise ValueError('Derived vote changed')
            if json.loads(record['response_raw'])!=r:raise ValueError('Raw response changed')
            byitem[key['item_id']]=record
        byjudge[judge]=byitem
    if logs['a']['context_id']==logs['b']['context_id']:raise ValueError('Two fresh passes required')
    counts=Counter();critic=[]
    for item in sorted(byjudge['a']):
        a,b=(byjudge[j][item] for j in ['a','b'])
        if (a['packet']['source'],a['packet']['target_reference'])!=(b['packet']['source'],b['packet']['target_reference']):
            raise ValueError('Natural pairs differ between judges')
        va,vb=(r['derived']['full_coverage'] for r in [a,b])
        counts['both_full' if va and vb else 'both_not_full' if not va and not vb else 'disagree']+=1
        counts['original_unclear_a']+=a['response']['status']=='unclear'
        counts['original_unclear_b']+=b['response']['status']=='unclear'
        critic.append({'item_id':item,'question':a['packet']['question'],
                       'source':a['packet']['source'],'target_reference':a['packet']['target_reference'],
                       'decisions':{j:{'response':byjudge[j][item]['response'],
                                       'derived':byjudge[j][item]['derived']} for j in ['a','b']}})
    write(NATURAL/'critic-packet.json',{'items':critic,'rubric':(BASE/'validation_v5/rubric.md').read_text(),
                                      'natural_input_contract':SUPPLEMENT})
    result={'pairs':120,**dict(counts),'boolean_agreement':(counts['both_full']+counts['both_not_full'])/120,
            'interpretation':'Fixed diagnostic sample, not natural accuracy or human validation. Source review still required.',
            'untouched_outcomes_cleared':False}
    write(NATURAL/'agreement-aggregate.json',result)
    return result


if __name__=='__main__':
    if platform.system()=='Darwin':raise SystemExit('Keep raw processing remote')
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','save','summary'])
    p.add_argument('--judge',choices=['a','b']);p.add_argument('--packet',type=Path);p.add_argument('--response',type=Path)
    a=p.parse_args()
    print(json.dumps(prepare() if a.mode=='prepare' else summary() if a.mode=='summary' else save(a.judge,a.packet,a.response)))
