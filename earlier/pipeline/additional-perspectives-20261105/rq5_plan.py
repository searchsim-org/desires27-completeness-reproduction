#!/usr/bin/env python3
"""Freeze metadata-only calibration and test generation requests for RQ5."""
import argparse
import hashlib
import json
from pathlib import Path
from rq5_selection import specification_pool,identity_digest,amortized_extra_samples
from rq5_generate import check_plan


def make_calibration(split):
    calibration=split['calibration_issues'];test=split['test_issues']
    if len(calibration)!=5 or len(test)!=55 or set(calibration)&set(test):
        raise ValueError('Need disjoint existing five development / 55 untouched issue hashes')
    if len(set(calibration+test))!=60:raise ValueError('Duplicate issue identity')
    specs=specification_pool()
    plan={'version':'rq5-generations-v1','split':'calibration','specifications':specs,
          'calibration_issues':calibration,'test_issues':test,
          'requests':[{'issue':q,'seed':s,'spec_id':a['spec_id'],'draw':0}
                      for q in calibration for s in [27,28,29] for a in specs],
          'input_split_digest':identity_digest(split),'coverage_scoring_enabled':False,
          'reference_text_used_in_prompts':False}
    check_plan(plan)
    return plan


def make_test(frozen,selection_sha256):
    specs=frozen['specifications'];populations=frozen['populations'];k=frozen['k']
    methods=['greedy','random','model_balanced','embedding_diversity']
    settings=[(q,s) for q in frozen['test_issues'] for s in frozen['generation_seeds']]
    calibration_calls=len(specs)*len(frozen['calibration_issues'])*len(frozen['generation_seeds'])
    extra=amortized_extra_samples(calibration_calls,settings,k)
    requests={};members={m:[] for m in methods+['additional_generation']}
    def append(method,row):
        key=identity_digest(row);requests[key]=row;members[method].append(key)
    for q,s in settings:
        for method in methods:
            chosen=populations[method]
            if isinstance(chosen,dict):chosen=chosen[str(s)]
            if len(chosen)!=k or len(set(chosen))!=k:raise ValueError('Frozen population size changed')
            for sid in chosen:append(method,{'issue':q,'seed':s,'spec_id':sid,'draw':0})
        # Alternate the no-profile model to balance odd-sample settings without
        # consulting a test answer. A draw is a genuinely separate RNG realization.
        start=int(identity_digest(['rq5-baseline-family',q,s])[:8],16)%2
        for i in range(extra[q,s]):
            family=['mistral','qwen'][(i+start)%2]
            append('additional_generation',{'issue':q,'seed':s,'spec_id':family+':no-profile','draw':i//2})
    plan={'version':'rq5-generations-v1','split':'test','specifications':specs,
          'selection_sha256':selection_sha256,'requests':[requests[k] for k in sorted(requests)],
          'logical_request_keys_by_method':members,'calibration_calls':calibration_calls,
          'logical_test_calls_by_method':{m:len(v) for m,v in members.items()},
          'selection_calibration_calls':{'greedy':calibration_calls,'embedding_diversity':calibration_calls,
                                         'random':0,'model_balanced':0,'additional_generation':0},
          'physical_calls':len(requests),'reference_text_used_in_prompts':False,
          'cost_scope':'Generation calls; calibration charged, annotation and embedding inference separately accounted. No equal-total-cost claim.'}
    check_plan(plan)
    return plan


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['calibration','test'])
    p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();source=json.loads(a.input.read_text())
    result=make_calibration(source) if a.mode=='calibration' else make_test(source,hashlib.sha256(a.input.read_bytes()).hexdigest())
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({'split':result['split'],'physical_requests':len(result['requests']),
                      'logical_calls':result.get('logical_test_calls_by_method',{})}))
