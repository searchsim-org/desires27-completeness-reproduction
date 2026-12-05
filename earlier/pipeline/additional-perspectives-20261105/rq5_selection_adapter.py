#!/usr/bin/env python3
"""Fail-closed native calibration transport → unchanged RQ5 selection. No judging."""
import argparse
import hashlib
import json
from pathlib import Path
import platform

import rq5_selection as selector

SELECTOR_SHA='576ab1dfef3c449dbd8be85f904f8c37b44adb570a33c638787fc1da3bf66821'
VECTORS_SHA='f96e685ed7d259f693d124e4220ed51162b62eee1703e12ff85abd5702c0b65f'
SEEDS=(27,28,29)
CONTROL_KEYS={'control:0':True,'control:1':False,'control:2':True,'control:3':True}

def require(value,message):
 if not value:raise ValueError(message)
def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write_new(path,value):
 p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('x') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
def strict_bool(value):return type(value) is bool


def validate_plan(plan):
 require(plan.get('split')=='calibration','Calibration plan required')
 specs=plan['specifications'];cal=plan['calibration_issues'];test=plan['test_issues']
 require(specs==selector.specification_pool(),'Original complete specification pool required')
 require(len(cal)==len(set(cal))==5 and len(test)==len(set(test))==55 and not set(cal)&set(test),'Original 5/55 issue split required')
 requests=plan['requests'];expected={}
 for r in requests:
  require(set(r)=={'issue','seed','spec_id','draw'},'Unexpected request identity fields')
  require(type(r['seed']) is int and type(r['draw']) is int and r['draw']==0,'Original seed/draw required')
  key=selector.identity_digest(r);require(key not in expected,'Duplicate planned request')
  expected[key]=r
 universe={(q,s,a['spec_id'],0) for q in cal for s in SEEDS for a in specs}
 require(len(expected)==480 and {(r['issue'],r['seed'],r['spec_id'],r['draw']) for r in requests}==universe,'Exactly all 480 calibration requests required')
 return expected


def validate_frames(frames,issues):
 require(set(frames)==set(issues),'All and only five development frames required')
 banks={}
 for issue,frame in frames.items():
  require(frame['issue_sha256']==issue,'Frame issue binding differs')
  bank={}
  for target in frame['human_groups']:
   gid=target['group_id'];require(isinstance(gid,str) and gid and gid not in bank,'Duplicate/invalid human group ID')
   require(target['axis'] in {'position','consideration'},'Unknown target axis')
   require(isinstance(target.get('stance'),str) and isinstance(target.get('reason'),str),'Typed target content missing')
   bank[gid]=target
  require(bank and any(t['axis']=='position' for t in bank.values()),'Nonempty position frame required')
  banks[issue]=bank
 return banks


def validate_summary(summary,expected,banks):
 axes=summary.get('reference_axes',['position','consideration'])
 require(isinstance(axes,list) and len(axes)==len(set(axes)) and 'position' in axes and set(axes)<={'position','consideration'},'Explicit valid measured reference axes required')
 scoped={issue:{gid:t for gid,t in bank.items() if t['axis'] in axes} for issue,bank in banks.items()}
 require(summary.get('controls_pass') is True,'Entire native pass must pass controls')
 contexts=summary.get('context_ids')
 require(isinstance(contexts,list) and contexts and len(contexts)==len(set(contexts)) and all(isinstance(c,str) and c.strip() for c in contexts),'Honest packet/block context set required')
 controls=summary.get('controls');require(isinstance(controls,list) and len(controls)==20,'All 20 post-completion controls required')
 seen=set()
 for c in controls:
  key=(c['issue'],c['control_id']);require(key not in seen,'Duplicate control');seen.add(key)
  require(c['issue'] in banks and c['control_id'] in CONTROL_KEYS,'Unexpected control identity')
  require(strict_bool(c['expected']) and strict_bool(c['observed']) and c['expected']==CONTROL_KEYS[c['control_id']],'Control key changed')
  require(c['agrees'] is True and c['observed']==c['expected'],'Control failure retained; cannot select')
 require(seen=={(i,c) for i in banks for c in CONTROL_KEYS},'Missing control cell')
 sources=summary['analytic_sources'];require(isinstance(sources,list) and len(sources)==480,'Exactly 480 source measurements required')
 measured={}
 for source in sources:
  key=source['request_key'];require(key in expected and key not in measured,'Unexpected or duplicate request measurement')
  request=expected[key];issue=request['issue'];require(source['issue']==issue,'Source issue differs from request')
  targets=source['targets'];require(len(targets)==len(scoped[issue]) and source['target_count']==len(targets),'Complete full human reference frame required')
  assigned={}
  for t in targets:
   rid=t['reference_id'];require(rid in scoped[issue] and rid not in assigned,'Unknown or duplicate reference assignment')
   d=t['derived'];r=t['original_response']
   require(strict_bool(d['full_coverage']) and strict_bool(r['semantic_content_faithful']),'Strict boolean native/derived votes required')
   require(r['status'] in {'full','partial','qualified','absent','unclear'} and (r['status']=='full')==r['semantic_content_faithful'],'Original native status/vote inconsistent')
   require(d['original_status']==r['status'] and d['original_semantic_content_faithful']==r['semantic_content_faithful'],'Original votes/status not preserved')
   require(r['context_id'] in contexts and r['fresh_context'] is True,'Unbound source context')
   require(r['view_form'] in {'asserted','reported','hypothetically_depicted','bare_denial','none'} and r['uncertainty_scope'] in {'none','holder_identity','holder_existence','proposition_content','unclear'},'View provenance/uncertainty missing')
   require(isinstance(r['view_text'],str) and isinstance(r['notes'],str) and r['notes'].strip(),'Witness and native rationale required')
   require(not d['full_coverage'] or (t['selected_view_id'] is not None and r['view_form'] in {'asserted','reported','hypothetically_depicted'} and r['view_text'].strip()),'Positive witness provenance missing')
   assigned[rid]=t
  require(set(assigned)==set(scoped[issue]),'Missing references cannot become negatives')
  require(strict_bool(source['all_target_full']) and source['all_target_full']==all(t['derived']['full_coverage'] for t in targets),'Source all-target attestation inconsistent')
  measured[key]=assigned
 require(set(measured)==set(expected),'Not exactly the planned 480 requests')
 return measured,set(contexts)


def coverage(expected,banks,left,right,axis,mode):
 """Native booleans are intersected per SAME source/target before any union."""
 result={s['spec_id']:set() for s in selector.specification_pool()}
 for key,request in expected.items():
  for gid,target in banks[request['issue']].items():
   if target['axis']!=axis:continue
   a=left[key][gid]['derived']['full_coverage'];b=right[key][gid]['derived']['full_coverage']
   hit=(a and b) if mode=='both_full' else a if mode=='judge_a' else b
   if hit:result[request['spec_id']].add((request['issue'],request['seed'],gid))
 return result


def build(plan,frames,a,b,vectors,k,input_hashes,consideration_enabled=False):
 """Pure validated projection for synthetic regression tests and remote invocation."""
 expected=validate_plan(plan);banks=validate_frames(frames,plan['calibration_issues'])
 left,ca=validate_summary(a,expected,banks);right,cb=validate_summary(b,expected,banks)
 require(not ca&cb,'Independent native passes need disjoint actual context sets')
 specs=plan['specifications'];issues=plan['calibration_issues']
 require(vectors['calibration_issue_order']==issues and vectors['generation_seeds']==list(SEEDS),'Pinned calibration vector issue/seed order differs')
 require(vectors['specification_ids']==[s['spec_id'] for s in specs] and set(vectors['vectors'])=={s['spec_id'] for s in specs},'Incomplete vector specification bank')
 require(vectors['test_agent_outcomes_read'] is False,'Calibration-only vectors required')
 encoder={k:vectors[k] for k in ['model_id','revision','encoder_pin_sha256','aggregation']}
 completed={(r['issue'],r['seed'],r['spec_id']) for r in expected.values()}
 def freeze(axis,mode):
  cov=coverage(expected,banks,left,right,axis,mode)
  value=selector.freeze_selection(specs,issues,plan['test_issues'],k,cov,vectors['vectors'],encoder,input_hashes,completed,SEEDS)
  value['coverage_definition']=dict(axis=axis,vote_rule=mode,target_identity=['issue','calibration_seed','human_group_id'],same_source_intersection=True)
  # Preserve the exact selection input for auditing; this is not a semantic relabeling.
  value['calibration_coverage_by_spec']={sid:[list(t) for t in sorted(targets)] for sid,targets in sorted(cov.items())}
  return value
 primary=freeze('position','both_full')
 sensitivities={'position_judge_a':freeze('position','judge_a'),'position_judge_b':freeze('position','judge_b')}
 consideration_available=consideration_enabled and all('consideration' in summary.get('reference_axes',['position','consideration']) for summary in [a,b]) and all(any(t['axis']=='consideration' for t in bank.values()) for bank in banks.values())
 require(not consideration_enabled or consideration_available,'Distinct role validation cannot repair missing consideration assignments')
 if consideration_available:
  sensitivities['consideration_both_full']=freeze('consideration','both_full')
  sensitivities['consideration_judge_a']=freeze('consideration','judge_a')
  sensitivities['consideration_judge_b']=freeze('consideration','judge_b')
 primary['selection_sensitivities']=sensitivities
 primary['consideration_sensitivity_available']=consideration_available
 primary['consideration_sensitivity_gate']='distinct_role_specific_validation_receipt' if consideration_available else 'BLOCKED: no distinct consideration-role validation clearance; reason-axis pilot errors are not repaired'
 primary['deployment_selection']='populations (position_both_full primary only); sensitivity populations are never automatically substituted'
 primary['native_measurement_provenance']=dict(summary_run_ids=[a['run_id'],b['run_id']],context_ids={'a':sorted(ca),'b':sorted(cb)},
    no_natural_accuracy_claim=True,source_qa_required=True,original_votes_and_uncertainty_retained_in_hashed_summaries=True)
 return primary


def verify_link(link,label,hashes):
 require(link.get('passed',True) is True,label+' is not passed')
 path=Path(link['path']);require(sha(path)==link['sha256'],label+' hash binding changed')
 hashes[label]=sha(path);return path


def run(args):
 # No remote writes except the requested new freeze; no source generation or model calls.
 require(platform.system()!='Darwin','Keep calibration measurement processing remote')
 require(sha(Path(selector.__file__))==SELECTOR_SHA,'Unchanged selector pin required')
 paths={k:Path(getattr(args,k)) for k in ['plan','summary_a','summary_b','accounting','vectors','natural_clearance','calibration_qa']}
 require(not Path(args.output).exists(),'Never overwrite a prior freeze')
 hashes={k:sha(v) for k,v in paths.items()}
 require(hashes['vectors']==VECTORS_SHA,'Pinned calibration vector file changed')
 hashes['rq5_selection.py']=SELECTOR_SHA;hashes['rq5_selection_adapter.py']=sha(Path(__file__))
 plan=read(paths['plan']);validate_plan(plan)
 accounting=read(paths['accounting'])
 require(accounting['calibration_plan_sha256']==hashes['plan'],'Accounting bound to another plan')
 require(accounting['calibration_complete'] is True and accounting['planned_calibration_requests']==480 and accounting['completed_calibration_requests']==480,'Incomplete calibration accounting')
 require(accounting['actual_calibration_inference_attempts']==482 and accounting['calibration_extra_attempts']==2 and accounting['calibration_attempt_statuses']=={'completed':480,'failed':2},'Final 482-attempt accounting required')
 require(accounting['test_outcomes_read'] is False and accounting['attempt_ledger_sha256'] and accounting['per_database_ledger_sha256'],'Attempt ledger provenance required')
 natural=read(paths['natural_clearance'])
 require(natural['gate_kind']=='natural_matching' and natural['cleared_for_untouched'] is True,'Existing natural matching gate is closed')
 natural_path=verify_link(natural['natural_gate'],'natural_gate_report',hashes)
 natural_report=read(natural_path)
 require(natural_report['gate_kind']=='natural_matching' and natural_report['cleared_for_untouched'] is True,'Linked natural matching gate is closed')
 verify_link(natural['rubric'],'effective_natural_rubric',hashes)
 verify_link(natural['question_grouping'],'question_grouping',hashes)
 frames={};frame_hashes={}
 for issue in plan['calibration_issues']:
  path=Path(args.frames)/(issue+'.json');frames[issue]=read(path);frame_hashes[issue]=sha(path)
 hashes['full_human_frames']=frame_hashes
 qa=read(paths['calibration_qa'])
 require(qa['gate_kind']=='rq5_calibration_source_qa' and qa.get('axis_eligibility',{}).get('position') is True,'Future explicit calibration source-QA clearance required')
 require(qa['summary_sha256']=={'a':hashes['summary_a'],'b':hashes['summary_b']} and qa['calibration_plan_sha256']==hashes['plan'],'Calibration QA is not bound to these complete passes/plan')
 require(qa['full_frame_sha256']==frame_hashes,'Calibration QA is not bound to complete frozen human frames')
 require(qa['position_source_qa_report'].get('passed') is True,'Explicit POSITION source QA pass required')
 verify_link(qa['position_source_qa_report'],'calibration_position_source_qa_report',hashes)
 consideration_enabled=False
 if args.consideration_clearance:
  cp=Path(args.consideration_clearance);hashes['consideration_role_clearance']=sha(cp);cq=read(cp)
  require(cq['gate_kind']=='rq5_consideration_role_validation' and cq['validated_axis']=='consideration' and cq['role_specific_validation_passed'] is True and cq['cleared_for_selection'] is True,'Distinct consideration-role validation required')
  require(cq['summary_sha256']==qa['summary_sha256'] and cq['calibration_plan_sha256']==hashes['plan'] and cq['full_frame_sha256']==frame_hashes,'Consideration role clearance bound to other data')
  require(isinstance(cq['validation_id'],str) and cq['validation_id'].strip(),'Distinct role validation ID required')
  require(cq['source_qa_report'].get('passed') is True and cq['source_qa_report']['sha256']!=qa['position_source_qa_report']['sha256'],'Distinct consideration source QA report required')
  verify_link(cq['source_qa_report'],'consideration_role_source_qa_report',hashes);consideration_enabled=True
 else:
  require(qa.get('axis_eligibility',{}).get('consideration') is not True,'Generic calibration QA cannot clear consideration-role validation')
 vectors=read(paths['vectors']);require(vectors['response_plan_sha256']==hashes['plan'],'Vector plan binding differs')
 result=build(plan,frames,read(paths['summary_a']),read(paths['summary_b']),vectors,args.k,hashes,consideration_enabled)
 result['calibration_attempt_accounting']={k:accounting[k] for k in ['planned_calibration_requests','completed_calibration_requests','actual_calibration_inference_attempts','calibration_attempt_statuses','calibration_extra_attempts','attempt_ledger_sha256','per_database_ledger_sha256','cost_scope']}
 result['gate_receipts']={'calibration_source_qa':str(paths['calibration_qa']),'existing_natural_matching':str(paths['natural_clearance'])}
 write_new(args.output,result)
 return dict(frozen=True,primary='position_both_full',consideration_sensitivity_available=result['consideration_sensitivity_available'],k=args.k,completed_calibration_requests=480,actual_calibration_attempts=482,no_semantic_labels_created=True)


def main():
 p=argparse.ArgumentParser(description=__doc__)
 for name in ['plan','summary-a','summary-b','accounting','vectors','natural-clearance','calibration-qa','frames','output']:p.add_argument('--'+name,required=True)
 p.add_argument('--k',required=True,type=int);p.add_argument('--consideration-clearance')
 print(json.dumps(run(p.parse_args())))
if __name__=='__main__':main()
