"""Concurrent completion of an existing case; unchanged prompts and request keys."""
import hashlib,json,os,pathlib,sys
import measure_resilient as worker
assert os.environ.get('SLURM_JOB_ID')
plan=json.loads((worker.ROOT/'measurement-transport-recovery.json').read_text())
assert hashlib.sha256(pathlib.Path(worker.__file__).read_bytes()).hexdigest()==plan['code_sha256']['measure_resilient.py']
cases=json.loads((worker.ROOT/'pilot-cases.json').read_text())
index=int(sys.argv[1]);assert index in [2,3]
client=worker.Client()
for model in worker.MODELS:
    worker.measure(client,cases[index],model)
print(json.dumps({'case_index':index,'fixed_queue_traversed':True,'new_conditions':0,'shared_budget_and_request_cache':True}))
