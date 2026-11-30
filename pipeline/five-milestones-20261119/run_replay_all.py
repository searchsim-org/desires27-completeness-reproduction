import importlib.util,json,os,pathlib,sys,hashlib
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
assert os.environ.get('SLURM_JOB_ID');sys.path.insert(0,str(BASE/'interaction-code'))
spec=importlib.util.spec_from_file_location('original_interaction_runner',BASE/'interaction-code/run.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
module.ROOT=BASE/'facilitator-replay-v2'
freeze=json.loads((module.ROOT/'recovery-summary.json').read_text())
assert hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()==freeze['code_sha256']['run_replay_all.py']
module.main(sys.argv[1],sys.argv[2])
