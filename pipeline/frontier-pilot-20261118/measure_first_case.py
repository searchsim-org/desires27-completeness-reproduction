"""Start the first completed question's frozen primary measurement while generation proceeds."""
import os,json,time
from run import ROOT,MODELS,Client,measure
assert os.environ.get('SLURM_JOB_ID')
cases=json.loads((ROOT/'pilot-cases.json').read_text());case=cases[0];client=Client()
for model in MODELS:
 assert (ROOT/'generations'/(case['id']+'-'+model+'.json')).exists()
 measure(client,case,model)
print('First-question primary measurements complete.',flush=True)
