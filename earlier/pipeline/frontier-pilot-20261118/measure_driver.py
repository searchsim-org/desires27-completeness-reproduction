import json,os,sys,time,pathlib,hashlib
if sys.argv[1]=='primary':import measure_resilient as worker
elif sys.argv[1]=='fable':import measure_fable_resilient as worker
else:raise ValueError('Unknown worker')
assert os.environ.get('SLURM_JOB_ID')
plan=json.loads((worker.ROOT/'measurement-transport-recovery.json').read_text())
name=pathlib.Path(worker.__file__).name
assert hashlib.sha256(pathlib.Path(worker.__file__).read_bytes()).hexdigest()==plan['code_sha256'][name]
cases=json.loads((worker.ROOT/'pilot-cases.json').read_text());client=worker.Client();deadline=time.time()+3.5*3600
for c in cases:
 for model in worker.MODELS:
  while not (worker.ROOT/'generations'/(c['id']+'-'+model+'.json')).exists():
   if time.time()>deadline:raise RuntimeError('Generation wait deadline')
   time.sleep(10)
  worker.measure(client,c,model)
print('Queue traversed; incomplete frames remain explicitly missing.',flush=True)
