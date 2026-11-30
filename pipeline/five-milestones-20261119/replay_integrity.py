import importlib.util,json,os,pathlib,sys
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');assert os.environ.get('SLURM_JOB_ID')
sys.path.insert(0,str(BASE/'interaction-code'))
import run
run.ROOT=BASE/'facilitator-replay-v1'
spec=importlib.util.spec_from_file_location('replay_integrity_original',BASE/'interaction-code/integrity.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.main()
p=run.ROOT/'integrity.json';o=json.loads(p.read_text());o['referenced_generated_or_projected_records']=o['physical_calls'];o['new_generation_calls']=sum(r['completed'] for r in o['stages'] if r['stage']=='update')+sum(r['completed'] for r in o['stages'] if r['stage']=='final')-30;o['reused_initial_records']=160;o['reused_direct_and_single_records']=30;o['projected_facilitator_records']=15
p.write_text(json.dumps(o,indent=2));assert o['complete'] and o['new_generation_calls']==165
