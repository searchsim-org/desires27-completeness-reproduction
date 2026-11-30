"""Merge only closed shards; enforce exact request identities and counts."""
from study_prompts import prompt as _prompt
import hashlib,json,os,pathlib,sqlite3
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'facilitator-replay-v3'
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
assert os.environ.get('SLURM_JOB_ID');plan=json.loads((ROOT/'plan.json').read_text());expected={digest({'stage':'final','issue':c['issue'],'candidate':None,'selector':c['selector'],'condition':condition}) for c in plan['cells'] for condition in ['private','ordinary','facilitated','direct','single']};events={};attempts=[];loads={};sources={}
for selector in ['complementary','top_individual','random']:
 path=ROOT/'readout-shards'/selector/'outputs/final-qwen.sqlite';db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);assert db.execute('pragma quick_check').fetchone()[0]=='ok';rows=list(db.execute('select request_key,payload from events'));assert len(rows)==25
 for key,payload in rows:
  assert key not in events and key in expected;record=json.loads(payload);assert record['identity']['selector']==selector and not record['references_used'];events[key]=payload
 attempts+=list(db.execute('select request_key,status,started,error_type from attempts'));loads[selector]=dict(db.execute('select key,value from meta where key=?',('model_load',)));db.close();sources[selector]=hashlib.sha256(path.read_bytes()).hexdigest()
assert set(events)==expected
destination=ROOT/'outputs/final-qwen.sqlite';db=sqlite3.connect(destination);assert db.execute('select count(*) from events').fetchone()[0]==0
db.executemany('insert into events values(?,?)',events.items());db.executemany('insert into attempts values(?,?,?,?)',attempts);db.commit();db.close()
with (ROOT/'readout-shard-merge.json').open('x') as f:json.dump({'shards':3,'final_calls':75,'duplicate_requests':0,'source_sha256':sources,'model_loads':loads,'parent_plan_unchanged':True},f,indent=2)
print(json.dumps({'merged_requests':75,'all_expected_identities':True}))
