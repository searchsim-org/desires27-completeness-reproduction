"""Validate and grade complete typed-control submissions; no inference calls.

Preserve originals, including malformed responses. No keys are displayed during
native judging. Status subtype differences are reported, not silently corrected.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

EXTRA = {'reason_content_faithful', 'stance_context_compatibility', 'reason_evidence', 'context_evidence'}


def load(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def derive(packet, response, core):
    if set(response) != set(packet['response_fields']):
        raise ValueError('Incorrect typed response fields')
    if type(response['reason_content_faithful']) is not bool:
        raise ValueError('Reason fidelity must be a native boolean')
    if response['stance_context_compatibility'] not in {'compatible','incompatible','unclear'}:
        raise ValueError('Invalid compatibility decision')
    for key in ['reason_evidence','context_evidence']:
        value = response[key]
        if not isinstance(value,str) or (value and value not in packet['source']):
            raise ValueError('Evidence must be an exact contiguous source quotation')
    if response['reason_content_faithful'] and not response['reason_evidence']:
        raise ValueError('Faithful reason requires source evidence')
    original = {k:v for k,v in response.items() if k not in EXTRA}
    pair = {'run_id':packet['run_id'], 'packet_id':packet['packet_id'],
            'source':packet['source'],
            'target':json.dumps(packet['target'],ensure_ascii=False,sort_keys=True)}
    base = core.derive(pair,original)
    compatible = response['stance_context_compatibility']=='compatible'
    if response['semantic_content_faithful'] and not (compatible and response['reason_content_faithful']):
        raise ValueError('Original full vote contradicts typed native judgments')
    # No bare-reason identity shortcut; typed context and native reason vote
    # cannot be bypassed by finding target words in the source.
    full = base['full_coverage'] and compatible and response['reason_content_faithful']
    return {'full_coverage':full, 'core_projection':base,
            'reason_content_faithful':response['reason_content_faithful'],
            'stance_context_compatibility':response['stance_context_compatibility']}


def grade(root, judge, core, output):
    public, answers = root/'frozen'/('public-'+judge), root/('responses-'+judge)
    ids = {p.stem for p in public.glob('*.json')}
    present = {p.stem for p in answers.glob('*.json') if p.name not in {'run-attestation.json','ATTESTATION.json'}}
    if len(ids)!=24 or present != ids:
        raise ValueError('Complete 24-case pass required before grading')
    keyfile = root/'frozen/private/expected-keys.json'
    keys = {k['packet_id']:k for k in load(keyfile)['keys'] if k['judge_pass']==judge}
    rows, contexts = [],set()
    for pid in sorted(ids):
        packet_path, answer_path = public/(pid+'.json'), answers/(pid+'.json')
        packet, response, key = load(packet_path), load(answer_path), keys[pid]
        if sha(packet_path)!=key['packet_sha256']:
            raise ValueError('Frozen packet changed')
        result = derive(packet,response,core)
        contexts.add(response['context_id'])
        expected = key['expected']
        comparisons = {
            'full_coverage':result['full_coverage']==expected['semantic_content_faithful'],
            'reason_fidelity':response['reason_content_faithful']==expected['reason_content_faithful'],
            'context_compatibility':response['stance_context_compatibility']==expected['stance_context_compatibility']}
        rows.append({'packet_id':pid,'response_sha256':sha(answer_path),
                     'construction_label':key['construction_label'],'projection':result,
                     'comparisons':comparisons,'passed':all(comparisons.values()),
                     'other_field_comparisons':{k:response[k]==v for k,v in expected.items() if k not in ['reason_content_faithful','stance_context_compatibility']}})
    if len(contexts)!=1:
        raise ValueError('One honest fresh context per complete control pass required')
    record = {'version':'typed-consideration-control-grade-v1','judge_pass':judge,
              'context_id':next(iter(contexts)),'cases':24,'passed':sum(r['passed'] for r in rows),
              'gate_pass':all(r['passed'] for r in rows),'rows':rows,
              'keyfile_sha256':sha(keyfile),'grader_sha256':sha(__file__),
              'interpretation':'Authored synthetic expectations only. No natural accuracy or bulk reason-matching clearance.'}
    with output.open('x') as stream:
        json.dump(record,stream,indent=2);stream.write('\n')
    return {k:record[k] for k in ['cases','passed','gate_pass']}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--core',type=Path,required=True)
    p.add_argument('--judge',choices=['a','b'],required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    spec=importlib.util.spec_from_file_location('frozen_v5_core',a.core)
    core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)
    if sha(a.core)!='55cd11db00e4ec330dc39f18117038274bfa7beade391c9c9b3fcc6c8dd3071f':
        p.error('Pinned v5 extraction/projection changed')
    print(json.dumps(grade(a.root,a.judge,core,a.output)))
