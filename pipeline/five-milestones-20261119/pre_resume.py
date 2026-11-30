"""Verify exact committed outputs and absence of unrecorded attempts before resuming."""
from study_prompts import prompt as _prompt
import hashlib,json,os,pathlib,sqlite3
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'facilitator-replay-v3'
assert os.environ.get('SLURM_JOB_ID');receipt=[]
for family in ['qwen','mistral']:
 p=ROOT/'outputs'/('update-'+family+'.sqlite');db=sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True)
 assert db.execute('pragma quick_check').fetchone()[0]=='ok'
 assert db.execute('select count(*) from attempts a left join events e using(request_key) where e.request_key is null').fetchone()[0]==0,'An attempt without saved output must not be blindly resampled'
 receipt.append({'family':family,'event_sha256':{k:hashlib.sha256(v.encode()).hexdigest() for k,v in db.execute('select request_key,payload from events')},'attempt_states':dict(db.execute('select status,count(*) from attempts group by status')),'model_load_metadata':dict(db.execute('select key,value from meta where key=?',('model_load',))) });db.close()
with (ROOT/'pre-resume-receipt.remote.json').open('x') as f:json.dump(receipt,f,indent=2)
summary={'families':[{'family':r['family'],'committed_outputs':len(r['event_sha256']),'attempts_without_saved_output':0,'attempt_states':r['attempt_states']} for r in receipt],'reason':'Shared SQLite reader/writer contention; annotation now waits until the complete generation bank is closed.','semantic_retry':False}
(ROOT/'resume-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
