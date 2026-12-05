"""Construct remote-only pilot cases before observing new outputs."""
from study_prompts import prompt as _prompt
import csv, hashlib, json, pathlib
from run import ROOT, MODELS, ROLES, BRANCHES, FINAL, digest

D=ROOT.parent
cases=[]
split=json.loads((D/'full-rq-execution-20261105-v1/prepared/split.json').read_text())
for issue in sorted(split['calibration_issues'])[:2]:
    p=D/'additional-perspectives-20261105-01/subscription-full/match-packets'/(issue+'.json')
    o=json.loads(p.read_text()); refs=[{'id':g['group_id'],'text':g['stance']} for g in o['human_groups'] if g['axis']=='position']
    assert refs and len({x['id'] for x in refs})==len(refs)
    cases.append({'id':'overton-'+issue[:12],'dataset':'overton_development','question':o['question'],'references':refs,'source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'reference_status':'existing automatically constructed human-reference positions'})
for domain in ['AskEconomics','PoliticalDiscussion']:
    candidates=sorted(ROOT.glob('wildscope/**/'+domain+'/opinions/*.csv'))
    selected=None
    for p in candidates:
        cluster=p.parent.parent/'clustersummaries'/(p.stem+'_clusters.json')
        if not cluster.exists():continue
        groups=json.loads(cluster.read_text())
        with p.open() as f: rows=list(csv.DictReader(f))
        if not rows or not 2<=len(groups)<=80:continue
        question=rows[0]['submission_title']+'\n'+rows[0]['submission_selftext']
        if not 20<=len(question)<=6000:continue
        selected={'id':'wildscope-'+domain+'-'+p.stem,'dataset':'wildscope','domain':domain,'question':question,'references':[{'id':str(g['id']),'text':g['summary']} for g in groups],'source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'reference_sha256':hashlib.sha256(cluster.read_bytes()).hexdigest(),'reference_status':_prompt('frontier-pilot-20261118', 'prepare.24.329')}
        break
    if selected is None:raise ValueError('No eligible public-domain case: '+domain)
    cases.append(selected)
plan={'version':'frontier-diagnostic-pilot-v1','date':'2026-11-18','case_selection':'first two lexicographic existing calibration hashes; first eligible lexicographic released file each from AskEconomics and PoliticalDiscussion, 2..80 clusters and question 20..6000 characters; fixed before generation','cases_metadata':[{k:v for k,v in c.items() if k not in ['question','references']}|{'reference_count':len(c['references'])} for c in cases],'case_bank_sha256':digest(cases),'models':MODELS,'roles':ROLES,'agents':10,'repetitions':1,'interaction_rounds':1,'branches':BRANCHES,'finalizer':FINAL,'shared_initial_outputs':True,'agent_max_tokens_including_reasoning':1024,'agent_requested_words':120,'final_max_tokens_including_reasoning':2048,'final_requested_words':600,'single_call_baseline':'same roles and final allowance, fewer total calls; not total-compute matched','comparison':'matched branch requests and caps, actual tokens and cost reported; pooled sets and common final readout evaluated separately','generation_calls':len(cases)*len(MODELS)*45,'judge_calls':len(cases)*len(MODELS)*9*2,'judges':['deepseek-flash','claude-sonnet-5-5'],'measurement':_prompt('frontier-pilot-20261118', 'prepare.28.1159'),'new_test_questions_from_original_55':0,'acceptance':'Descriptive paired gains/losses only. Four purposively structured questions and one repetition do not establish general effects. No stopping on positive results.','reference_leakage_guard':'generation prompts consume questions and roles only; reference records supplied solely during measurement','budget':'Anthropic cumulative50 incl prior19.141716; generation ceiling42 reserves8 for evaluation. DeepSeek separate5 incl preflight. Stop before request reservation exceeds limits.','deferred_tests':['128 versus longer allowance factorial','role-only versus demographic factorial','full 55-question calibrated selection','repeat-run uncertainty','DEBATE human dynamics diagnostic'],'code_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in pathlib.Path(__file__).parent.glob('*.py')}}
for name,obj in [('pilot-cases.json',cases),('pilot-freeze.json',plan)]:
    p=ROOT/name
    if p.exists():
        if json.loads(p.read_text())!=obj:raise ValueError('Existing freeze differs')
    else:
        with p.open('x') as f:json.dump(obj,f,indent=2)
print(json.dumps(plan,indent=2))
