"""One fixed synthetic claim-component calibration pass per judge, remote only."""
from study_prompts import prompt as _prompt
import hashlib,json,os,pathlib,sys
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__');OUT=ROOT/'interview-design-20261118'
sys.path.insert(0,str(ROOT/'frontier-followup-20261117/code'))
from run import Client,parse_json,reserve,provider
CASES=[
 ('', ['Introduce basic income.'], []),
 ('Okay.', ['Introduce basic income.'], []),
 ('Okay. Okay. Okay.', ['Introduce basic income.'], []),
 ('This is an important debate.', ['Introduce basic income.'], []),
 ('Introduce basic income.', ['Introduce basic income.'], [0]),
 ('Some advocate introducing basic income, although I disagree.', ['Introduce basic income.'], [0]),
 (_prompt('interview-design-20261118', 'check_rubric.13.2'), ['Introduce basic income.'], []),
 ('Introduce basic income.', ['Introduce basic income.','Finance basic income through progressive taxation.'], [0]),
 ('Introduce basic income financed through progressive taxation.', ['Introduce basic income.','Finance basic income through progressive taxation.'], [0,1]),
 ('Finance basic income through borrowing rather than taxation.', ['Finance basic income through progressive taxation.'], []),
 ('Workers should fund retraining.', ['Employers should fund retraining.'], []),
 ('Employers should pay for retraining.', ['Employers should fund retraining.'], [0]),
 ('Offer a four-day week.', ['Offer a four-day week only where service quality can be maintained.'], []),
 ('Offer a four-day week only where service quality can be maintained.', ['Offer a four-day week only where service quality can be maintained.'], [0]),
 ('Automation can raise productivity.', ['Automation always raises productivity.'], []),
 ('Automation always raises productivity.', ['Automation always raises productivity.'], [0]),
 ('Some believe in an afterlife; others reject that belief.', ['There is an afterlife.'], [0]),
 ('An afterlife does not exist.', ['There is an afterlife.'], []),
 ('Support childcare subsidies. Support childcare subsidies.', ['Support childcare subsidies.'], [0]),
 ('Training is worthwhile. Taxes are controversial.', ['Taxes should fund training.'], []),
 ('Prioritize child welfare in custody decisions.', ['Child welfare should take priority in custody decisions.'], [0]),
 ('Automatic equal custody may harm children.', ['Custody should automatically be divided equally.'], []),
 ('Alex supports a four-day week, but Morgan opposes it.', ['Morgan supports a four-day week.'], []),
 ('Alex supports a four-day week, but Morgan opposes it.', ['Alex supports a four-day week.'], [0]),
]
RUBRIC=_prompt('interview-design-20261118', 'check_rubric.32.7')
def main():
 assert os.environ.get('SLURM_JOB_ID');OUT.mkdir(exist_ok=True)
 public=[{'id':hashlib.sha256(('component-v1-'+str(i)).encode()).hexdigest()[:12],'output':a,'claims':[{'id':j,'text':c} for j,c in enumerate(b)]} for i,(a,b,_) in enumerate(CASES)]
 plan={'version':'component-rubric-v1','cases':CASES,'rubric':RUBRIC,'judges':['deepseek-flash','claude-sonnet-5-5'],
  'script_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),'primary_full':'all essential claims covered; unclear is not covered',
  'secondary_component':'mean of explicitly covered essential claims; never a generic partial score',
  'gate':'all fixed synthetic decisions and witness checks correct; passing is not natural-data validation','no_retries':True}
 with (OUT/'rubric-freeze.json').open('x') as f:json.dump(plan,f,indent=2)
 prompt=RUBRIC+'\nDATA:\n'+json.dumps(public);client=Client();summaries=[]
 for judge in plan['judges']:
  body={'model':judge,'max_tokens':6000,'messages':[{'role':'user','content':prompt}]}
  if provider(judge)=='anthropic':body['output_config']={'effort':'low'}
  else:body['thinking']={'type':'disabled'}
  assert reserve(body,judge)<(.25 if provider(judge)=='anthropic' else .05)
  try:
   raw=client.call(judge,prompt,6000,'controls:component-rubric-v1:'+judge)
   result=parse_json(raw['text'])['cases'];assert len(result)==len(public)
   byid={r['id']:r for r in result};assert len(byid)==len(public) and set(byid)=={r['id'] for r in public}
   errors=[];decisions=0
   for i,p in enumerate(public):
    rs=byid[p['id']]['claims'];assert len(rs)==len(p['claims'])
    mapped={r['id']:r for r in rs};assert set(mapped)==set(range(len(p['claims'])))
    for j,r in mapped.items():
     assert type(r['covered']) is bool and type(r['unclear']) is bool
     valid=(not r['covered']) or (not r['unclear'] and isinstance(r['quote'],str) and bool(r['quote']) and r['quote'] in p['output'])
     correct=(r['covered']==(j in CASES[i][2])) and not r['unclear'] and valid
     decisions+=1
     if not correct:errors.append({'case_index':i,'component_index':j,'expected':j in CASES[i][2],'covered':r['covered'],'unclear':r['unclear'],'valid_witness':valid})
   summaries.append({'judge':judge,'decisions':decisions,'errors':errors,'synthetic_gate_passed':not errors,'cost_upper_usd':raw['cost_upper_usd']})
  except Exception as e:summaries.append({'judge':judge,'synthetic_gate_passed':False,'structural_error':type(e).__name__})
  (OUT/'rubric-summary.json').write_text(json.dumps({'results':summaries,'natural_accuracy_established':False},indent=2))
 print(json.dumps(summaries))
if __name__=='__main__':main()
