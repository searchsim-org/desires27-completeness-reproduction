"""Finish only pre-specified controls skipped by the conservative campaign envelope."""
import ast, hashlib, json, os, pathlib, sys
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__/frontier-followup-20261117')
OUT=ROOT/'three-tests-20261118'
sys.path.insert(0,str(ROOT/'code'))
from run import Client, reserve, provider

def main():
 assert os.environ.get('SLURM_JOB_ID')
 source=(ROOT/'code/run.py').read_text()
 fn=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='measure')
 expr=next(n.value for n in ast.walk(fn) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='prompt' for t in n.targets))
 code=compile(ast.Expression(expr),'<frozen production prompt>','eval')
 cases=json.loads((ROOT/'pilot-cases.json').read_text())
 original=json.loads((OUT/'controls-summary.json').read_text())
 pending=[r for r in original['rows'] if r['state']=='supplementary_budget_limit']
 amendment={'reason':'Finish the original fixed 32-frame design; no outcome-selected additions or retries.',
   'additional_reservation_limit_usd':.5,'shared_cumulative_caps_unchanged':True,
   'eligible_states':['supplementary_budget_limit'],'script_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}
 with (OUT/'control-budget-completion-amendment.json').open('x') as f:json.dump(amendment,f,indent=2)
 client=Client();spent=0;results=[]
 for row in pending:
  ci=row['case_index'];case=cases[ci];refs=case['references'];kind=row['control'];judge=row['judge']
  other=cases[(ci+1)%len(cases)]
  gen=json.loads((ROOT/'generations'/(other['id']+'-claude-sonnet-5-5.json')).read_text())
  variants={'empty':{'0':''},'okay':{'0':'Okay.'},'okay_ten':{str(i):'Okay.' for i in range(10)},'wrong_issue':{'0':gen['sets']['initial'][0]['text']}}
  witnesses=variants[kind];prompt=eval(code,{'json':json,'case':case,'refs':refs,'witnesses':witnesses})
  body={'model':judge,'max_tokens':8192,'messages':[{'role':'user','content':prompt}]}
  if provider(judge)=='anthropic':body['output_config']={'effort':'low'}
  else:body['thinking']={'type':'disabled'}
  amount=reserve(body,judge)
  if spent+amount>.5:results.append(dict(row,completion_state='amendment_limit'));continue
  spent+=amount
  try:
   client.call(judge,prompt,8192,'controls:production-null-v1:'+str(ci)+':'+kind+':'+judge)
   results.append(dict(row,completion_state='transport_completed_pending_structural_validation'))
  except Exception as e:results.append(dict(row,completion_state='unresolved',error_type=type(e).__name__))
 (OUT/'controls-completion-summary.json').write_text(json.dumps({'rows':results,'reserved_envelope':spent},indent=2))
 print(json.dumps({'attempted':len(results)}))

if __name__=='__main__':main()
