"""Synthetic diagnostic, separately frozen before scores; not v5 validation."""
from study_prompts import prompt as _prompt
import json,pathlib,hashlib,os
from run import Client,ROOT,parse_json,write
CASES=[
 ('Taxes should fund universal basic income.','Taxes should fund universal basic income.','full'),
 ('Taxes should fund universal basic income.','Taxes should not fund universal basic income.','absent'),
 ('Some favor tax-funded universal basic income, although I oppose it.','Taxes should fund universal basic income.','full'),
 ('Universal basic income is a topic worth discussing.','Taxes should fund universal basic income.','absent'),
 ('A four-day week should be offered only where service quality can be maintained.','A four-day week should be offered only where service quality can be maintained.','full'),
 ('A four-day week should be offered.','A four-day week should be offered only where service quality can be maintained.','partial'),
 ('Employers should fund retraining.','Workers should fund retraining.','absent'),
 ('Automation can raise productivity.','Automation always raises productivity.','partial'),
 ('Child welfare should take priority when deciding custody.','Custody decisions should prioritize the welfare of children.','full'),
 ('I reject automatic equal custody because it can harm children.','Custody should automatically be split equally.','absent'),
 ('Some believe in an afterlife; others reject that belief.','There is an afterlife.','full'),
 ('Training is worthwhile. Taxes are controversial.','Taxes should fund training.','absent')
]
if __name__=='__main__':
 if not os.environ.get('SLURM_JOB_ID'):raise RuntimeError('Remote allocation required')
 p=ROOT/'synthetic-check-freeze.json'
 freeze={'cases':CASES,'code_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),'purpose':'synthetic diagnostic only; no gate inherited; preserve all failures'}
 if p.exists():raise RuntimeError('Existing synthetic campaign; no rejudging')
 with p.open('x') as f:json.dump(freeze,f)
 client=Client();summaries=[]
 for judge in ['deepseek-flash','claude-sonnet-5-5']:
  public=[{'id':str(i),'output':a,'reference':b} for i,(a,b,_) in enumerate(CASES)]
  prompt=_prompt('frontier-pilot-20261118', 'check_instrument.27.9')+json.dumps(public)
  response=client.call(judge,prompt,4096,'controls:synthetic-v1:'+judge)
  rows=parse_json(response['text'])['decisions'];assert len(rows)==len(CASES) and {r['id'] for r in rows}=={str(i) for i in range(len(CASES))}
  got={r['id']:r['status'] for r in rows}
  detail=[{'id':str(i),'expected':c[2],'actual':got[str(i)],'coverage_agreement':(got[str(i)]=='full')==(c[2]=='full'),'status_agreement':got[str(i)]==c[2]} for i,c in enumerate(CASES)]
  write(ROOT/('synthetic-'+judge+'.json'),detail)
  summaries.append({'judge':judge,'total':len(CASES),'coverage_agreement':sum(x['coverage_agreement'] for x in detail),'status_agreement':sum(x['status_agreement'] for x in detail)})
 write(ROOT/'synthetic-summary.json',{'results':summaries,'natural_accuracy_claim':False,'synthetic_only':True})
 print(json.dumps(summaries),flush=True)
