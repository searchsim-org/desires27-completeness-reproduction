#!/usr/bin/env python3
"""Record one bounded source review of the complete 120-pair natural audit."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import platform

ROOT=Path('__COMPLETENESS_ARCHIVE__/matching-validation-20261105-v5')
BASE=ROOT/'natural-development'
RULES={'none','holder_scope','extra_detail','missing_reason','missing_condition',
       'inferred_position','negation','wrong_scope','context_binding','other'}


def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,obj):
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('x') as f:json.dump(obj,f,ensure_ascii=False);f.write('\n')


def save(rows):
    items={r['item_id']:r for r in load(BASE/'critic-packet.json')['items']}
    n=0
    for row in rows:
        if set(row)!={'item_id','judge_a','judge_b'} or row['item_id'] not in items:
            raise ValueError('Wrong source review fields/identity')
        item=items[row['item_id']]
        for judge in ['judge_a','judge_b']:
            r=row[judge]
            if set(r)!={'assessment','rule','source_quote','reason'}:
                raise ValueError('Wrong individual review fields')
            if r['assessment'] not in ['consistent','clear_error','unclear'] or r['rule'] not in RULES:
                raise ValueError('Unknown review decision')
            if not r['reason'].strip():raise ValueError('Explicit rationale required')
            if r['source_quote'] and r['source_quote'] not in item['source']:
                raise ValueError('Source review quote not verbatim')
            if r['assessment']=='clear_error' and (r['rule']=='none' or not r['source_quote']):
                raise ValueError('Clear error needs specific rule and exact source evidence')
            if r['assessment']=='consistent' and r['rule']!='none':
                raise ValueError('Consistent decision cannot carry error label')
        write(BASE/'source-review'/(row['item_id']+'.json'),{
            **row,'reviewer':'native-v5-natural-source-critic',
            'context_id':'v5-natural-source-critic-20261105',
            'critic_packet_sha256':sha(BASE/'critic-packet.json'),
            'human_validated':False})
        n+=1
    return {'saved':n}


def finalize():
    data=load(BASE/'critic-packet.json');items={r['item_id']:r for r in data['items']}
    files={p.stem:p for p in (BASE/'source-review').glob('*.json')}
    if len(items)!=120 or set(files)!=set(items):raise ValueError('Complete 120-pair source review required')
    # This is a readiness gate, not an accuracy certificate. Keep critic flags
    # and original votes; do not silently replace or copy them into both judges.
    counts=Counter();common=defaultdict(set);flags=[]
    for iid in sorted(items):
        row=load(files[iid]);a,b=row['judge_a'],row['judge_b']
        if row['critic_packet_sha256']!=sha(BASE/'critic-packet.json'):raise ValueError('Input changed')
        for j,r in [('a',a),('b',b)]:counts[j+'_'+r['assessment']]+=1
        if a['assessment']=='clear_error' and b['assessment']=='clear_error' and a['rule']==b['rule']:
            common[a['rule']].add(iid)
        if any(r['assessment']!='consistent' for r in [a,b]):flags.append(iid)
    # Map common errors to distinct prespecified sampling cells, not repeated
    # targets in one cell. Selection metadata stay remote.
    selection=load(BASE/'private-selection-manifest.json')
    # Original preparer schemas are explicitly inspected by the caller; do not
    # infer or invent cells if the manifest schema changes.
    result={'gate_kind':'natural_matching','source_pairs':120,
            'review_counts':dict(counts),'common_clear_error_items':{k:sorted(v) for k,v in common.items()},
            'flagged_items':flags,'requires_cell_mapping_before_clearance':True,
            'cleared_for_untouched':False,
            'selection_manifest_sha256':sha(BASE/'private-selection-manifest.json'),
            'critic_packet_sha256':sha(BASE/'critic-packet.json'),
            'review_sha256':{k:sha(p) for k,p in files.items()},
            'interpretation':'Same-family contextual source review, not human accuracy. All original votes and unresolved cases retained.'}
    write(BASE/'source-review-aggregate.json',result)
    return {k:v for k,v in result.items() if k not in ['review_sha256','common_clear_error_items','flagged_items']}


if __name__=='__main__':
    if platform.system()=='Darwin':raise SystemExit('Keep source processing remote')
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['save','finalize']);a=p.parse_args()
    print(json.dumps(save(json.load(__import__('sys').stdin)) if a.mode=='save' else finalize()))
