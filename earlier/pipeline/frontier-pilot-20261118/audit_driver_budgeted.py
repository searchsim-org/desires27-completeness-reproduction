import json,os,time,pathlib,hashlib
from audit_run_budgeted import ROOT,MODELS,Client,measure
assert os.environ.get('SLURM_JOB_ID')
plan=json.loads((ROOT/'fable-audit-budget-amendment.json').read_text())
assert hashlib.sha256(pathlib.Path(__file__).with_name('audit_run_budgeted.py').read_bytes()).hexdigest()==plan['audit_copy_sha256']
cases=json.loads((ROOT/'pilot-cases.json').read_text());client=Client()
deadline=time.time()+3.5*3600
for case in cases:
 for model in MODELS:
  p=ROOT/'generations'/(case['id']+'-'+model+'.json')
  while not p.exists():
   if time.time()>deadline:raise RuntimeError('Generation wait deadline reached')
   time.sleep(10)
  measure(client,case,model)
print('Budgeted audit traversal complete; unresolved interrupted requests remain missing.',flush=True)
