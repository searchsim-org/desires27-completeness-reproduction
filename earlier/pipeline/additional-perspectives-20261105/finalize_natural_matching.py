#!/usr/bin/env python3
"""Clear a bounded automated matching protocol, never certify human accuracy."""
from collections import Counter
from datetime import datetime,timezone
import hashlib,json,platform
from pathlib import Path

R=Path('__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1')
B=Path('__COMPLETENESS_ARCHIVE__/matching-validation-20261105-v5')
N=B/'natural-development'
def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x') as f:json.dump(x,f,indent=2);f.write('\n')


def run():
    if platform.system()=='Darwin':raise ValueError('Keep source processing remote')
    synthetic=load(B/'private/gate.json')
    if synthetic.get('accepted') is not True:raise ValueError('Synthetic control gate failed')
    protocol=load(N/'protocol-before-judging.json')
    if protocol['helper_sha256']!=sha(B/'natural_v5.py'):raise ValueError('Natural procedure changed')
    selected=load(N/'private-selection-manifest.json')
    slots=selected['slots']
    byitem={s['item_id']:s for s in slots}
    if len(slots)!=120 or len(byitem)!=120:raise ValueError('Fixed natural sample changed')
    reviews={p.stem:load(p) for p in (N/'source-review').glob('*.json')}
    if set(reviews)!=set(byitem):raise ValueError('Incomplete source review')
    aggregate=load(N/'agreement-aggregate.json')
    common=set();uncertain=set();review_counts=Counter();cache=[]
    maps={j:{k['item_id']:k for k in load(N/('map-'+j+'.json'))['packets']} for j in ['a','b']}
    for iid,slot in byitem.items():
        review=reviews[iid]
        if review['critic_packet_sha256']!=sha(N/'critic-packet.json'):raise ValueError('Critic input changed')
        both=[review['judge_'+j] for j in ['a','b']]
        for j,verdict in zip(['a','b'],both):review_counts[j+'_'+verdict['assessment']]+=1
        cell=tuple(slot[k] for k in ['issue','family','condition','axis'])
        if all(x['assessment']=='clear_error' for x in both):common.add(cell)
        original={}
        for j in ['a','b']:
            key=maps[j][iid];record=load(N/('decisions-'+j)/(key['packet_id']+'.json'))
            if record['packet_sha256']!=key['packet_sha256']:raise ValueError('Source record changed')
            original[j]=record
        if any(x['assessment']!='consistent' for x in both) or original['a']['derived']['full_coverage']!=original['b']['derived']['full_coverage']:
            uncertain.add(iid)
        packet=original['a']['packet']
        cachekey=hashlib.sha256(json.dumps([packet['question'],packet['target_reference'],packet['source'],sha(N/'effective-rubric.txt')],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        cache.append({'cache_key':cachekey,'item_id':iid,'source_review_uncertain':iid in uncertain,
                      'original_derived_full':{j:original[j]['derived']['full_coverage'] for j in ['a','b']},
                      'original_record_paths':{j:str(N/('decisions-'+j)/(maps[j][iid]['packet_id']+'.json')) for j in ['a','b']},
                      'critic_record_path':str(N/'source-review'/(iid+'.json'))})
    if len(common)>=2:raise ValueError('Recurring common clear rule errors: untouched gate stays closed')
    groups=R/'embeddings/question-groups-v1/grouping-summary.json'
    if not groups.exists():raise ValueError('Freeze question groups before clearing test evaluation')
    if sha(R/'standard-generation/plan.json')!='03ee25e45c9765c26f5892e3869d8ee045df86c8297aafa9b67b72fcdb94e589':
        raise ValueError('Standard generation plan changed')
    report={'gate_kind':'natural_matching','cleared_for_untouched':True,
            'completed_utc':datetime.now(timezone.utc).isoformat(),
            'validation_scope':'Constructed expression invariants and fixed natural development source audit; not natural accuracy, human validation, or independent-provider certification.',
            'synthetic_controls_per_pass':145,'synthetic_agreement':synthetic['agree'],
            'natural_pairs':120,'natural_boolean_agreement':aggregate['boolean_agreement'],
            'source_review_counts':dict(review_counts),'common_clear_error_cells':len(common),
            'uncertain_natural_items':len(uncertain),
            'uncertainty_policy':'Preserve original two-context votes and source-review uncertainty; do not copy adjudication into both judges or treat disagreement ranges as truth bounds.',
            'rubric_sha256':sha(N/'effective-rubric.txt'),
            'natural_protocol_sha256':sha(N/'protocol-before-judging.json'),
            'source_selection_sha256':sha(N/'private-selection-manifest.json'),
            'source_review_sha256':sha(N/'source-review-aggregate.json'),
            'question_grouping_sha256':sha(groups),'paid_inference_API_calls':0,
            'previous_failed_v4_preserved':True,'untouched_outcomes_used_to_select_rules':False}
    write(N/'validated-pair-cache.json',{'records':cache,'interpretation':'Original votes retained; source uncertainty is not silently resolved.'})
    write(N/'final-readiness.json',report)
    receipt={'gate_kind':'natural_matching','cleared_for_untouched':True,
             'standard_generation_plan_sha256':sha(R/'standard-generation/plan.json'),
             'natural_gate':{'path':str(N/'final-readiness.json'),'sha256':sha(N/'final-readiness.json'),'passed':True},
             'rubric':{'path':str(N/'effective-rubric.txt'),'sha256':sha(N/'effective-rubric.txt')},
             'question_grouping':{'path':str(groups),'sha256':sha(groups)}}
    write(R/'clearance/untouched-clearance.json',receipt)
    return report


if __name__=='__main__':print(json.dumps(run()))
