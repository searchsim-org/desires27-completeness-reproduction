"""Aggregate-only completion check after the fixed interview array finishes."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,sqlite3
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
assert os.environ.get('SLURM_JOB_ID')
freeze=json.loads((ROOT/'interview-generation-freeze.json').read_text())
assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h for name,h in freeze['file_sha256'].items())
plan=json.loads((ROOT.parent/'full-rq-execution-20261105-v1/prepared/rq5-calibration-plan.json').read_text())
allowed=set(plan['calibration_issues']);manifest=json.loads((ROOT/'persona-manifest.json').read_text());rows=[]
for family in ['qwen','mistral']:
 path=ROOT/'interviews-v1'/family/'generations.sqlite';expected={hashlib.sha256(json.dumps(['interview-v1',issue,c['candidate_id'],27]).encode()).hexdigest() for issue in allowed for c in manifest['candidates'] if c['family']==family}
 if not path.exists():rows.append({'family':family,'completed':0,'expected':80,'missing_database':True});continue
 db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);events={key:json.loads(payload) for key,payload in db.execute('select request_key,payload from events')}
 assert set(events)<=expected
 for key,e in events.items():assert e['issue'] in allowed and e['family']==family and not e['references_in_prompt'] and not e['test_issue'] and not e['scored']
 rows.append({'family':family,'completed':len(events),'expected':80,'missing':len(expected-set(events)),
  'empty':sum(e['empty'] for e in events.values()),'at_token_cap':sum(e['at_token_cap'] for e in events.values()),
  'input_tokens':sum(e['input_tokens'] for e in events.values()),'output_tokens':sum(e['output_tokens'] for e in events.values()),
  'generation_seconds':sum(e['elapsed_seconds'] for e in events.values()),'attempt_states':dict(collections.Counter(x[0] for x in db.execute('select status from attempts'))),
  'database_sha256':hashlib.sha256(path.read_bytes()).hexdigest()});db.close()
report={'families':rows,'complete':sum(r['completed'] for r in rows)==160,'expected_total':160,'paid_API_calls':0,
 'scoring_or_selection_performed':False,'manuscript_changed':False,'raw_text_local':False,
 'freeze_sha256':hashlib.sha256((ROOT/'interview-generation-freeze.json').read_bytes()).hexdigest(),
 'integrity_code_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}
(ROOT/'interview-integrity.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
