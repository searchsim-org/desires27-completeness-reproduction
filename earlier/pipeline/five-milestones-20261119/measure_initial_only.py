"""Bounded concurrent measurement, with original records and missing labels retained."""
from study_prompts import prompt as _prompt
import collections,concurrent.futures,fcntl,hashlib,json,os,pathlib,sqlite3,sys,time
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');DEST=BASE/'five-milestone-measurement-v3'
sys.path.insert(0,str(BASE.parent/'frontier-followup-20261117/code'))
sys.path.append(str(BASE));from run import Client,reserve,digest as api_digest
from measure_interviews import project
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def objects(text):
 import re
 decoder=json.JSONDecoder()
 for m in re.finditer(r'\{',text):
  try:r,end=decoder.raw_decode(text,m.start())
  except ValueError:continue
  if isinstance(r,dict) and 'id' in r:yield r
def load_outputs(frame):
 result={};provenance=[]
 for i,s in enumerate(frame['sources']):
  path=pathlib.Path(s['path'])
  if not path.exists():return None
  try:
   db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);row=db.execute('select payload from events where request_key=?',(s['key'],)).fetchone();db.close()
  except sqlite3.OperationalError:return None
  if not row:return None
  r=json.loads(row[0]);assert r['identity']['issue']==frame['metadata']['issue'] and not r['references_used']
  result[str(i)]=r['text'];provenance.append(hashlib.sha256(row[0].encode()).hexdigest())
 return result,provenance
def save(p,obj):
 tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(obj));tmp.replace(p)
def main():
 assert os.environ.get('SLURM_JOB_ID');plan=json.loads((DEST/'plan.remote.json').read_text());extra=json.loads((DEST/'initial-incidence-overlap-freeze.json').read_text());assert sha(pathlib.Path(__file__))==extra['worker_sha256']
 (DEST/'decisions').mkdir(exist_ok=True)
 budget=DEST/'budget.json';lock=DEST/'budget.lock'
 if not budget.exists():save(budget,{'charged_or_reserved':0,'cap':plan['local_budget_usd'],'requests':{}})
 frames={f['frame_id']:f for f in plan['frames']};assert all(all(pathlib.Path(s['path']).name.startswith('initial-') for s in f['sources']) for f in frames.values() if f['metadata']['kind']=='individual_initial');loaded_cache={};client=Client();completed=0;deadline=time.monotonic()+105*60
 def execute(task,loaded):
  outputs,provenance=loaded;frame=frames[task['frame_id']];pid=task['task_id'];destination=DEST/'decisions'/(pid+'.json')
  if destination.exists():return
  prompt=plan['rubric']+'\n'+plan['transport']+'\nDATA:\n'+json.dumps({'question':plan['references'][frame['metadata']['issue']]['question'],'references':task['references'],'outputs':outputs})
  body={'model':plan['judge'],'max_tokens':4096,'messages':[{'role':'user','content':prompt}],'thinking':{'type':'disabled'}};amount=reserve(body,plan['judge'])
  with lock.open('a') as handle:
   fcntl.flock(handle,fcntl.LOCK_EX);b=json.loads(budget.read_text())
   if pid in b['requests']:return
   if b['charged_or_reserved']+amount>b['cap']:return
   b['charged_or_reserved']+=amount;b['requests'][pid]={'state':'reserved','amount':amount};save(budget,b)
  response=None
  try:
   tag='five-milestones:positions-v1:'+pid
   request_key=api_digest([tag,body]);prior=json.loads(client.ledger.read_text())['calls'].get(request_key)
   cached=bool(prior and prior['status']=='completed')
   response=client.call(plan['judge'],prompt,4096,tag)
   grouped=collections.defaultdict(list);invalid=set();refs={r['id']:r['text'] for r in task['references']}
   for row in objects(response['text']):
    rid=row.get('id')
    if not isinstance(rid,str) or rid not in refs:continue
    try:
     oid=row['output_id'];view=row['view_text'];assert oid in outputs or (oid is None and view=='')
     derived=project(row,outputs[oid] if oid in outputs else '',refs[rid]);grouped[rid].append((row,derived))
    except (AssertionError,KeyError,TypeError,ValueError):invalid.add(rid)
   decisions=[]
   for rid,rs in grouped.items():
    if rid in invalid or any(r!=rs[0] for r in rs):continue
    row,d=rs[0];decisions.append({'id':rid,**d,'output_id':row['output_id']})
   result={'state':'measured','task_id':pid,'frame_id':task['frame_id'],'decisions':decisions,
    'unresolved_reference_ids':sorted(set(refs)-{d['id'] for d in decisions}),'raw_response_sha256':hashlib.sha256(json.dumps(response,sort_keys=True).encode()).hexdigest(),'source_payload_sha256':provenance,'stop':response['stop'],'cost_upper_usd':0 if cached else response['cost_upper_usd'],'logical_cost_upper_usd':response['cost_upper_usd'],'exact_request_cache_reused':cached}
  except Exception as error:
   result={'state':'unresolved','task_id':pid,'frame_id':task['frame_id'],'decisions':[],'error_type':type(error).__name__,'missing_is_not_negative':True}
  with lock.open('a') as handle:
   fcntl.flock(handle,fcntl.LOCK_EX);b=json.loads(budget.read_text());actual=(0 if cached else response['cost_upper_usd']) if response else amount
   b['charged_or_reserved']+=actual-amount;b['requests'][pid]={'state':result['state'],'amount':actual};save(budget,b)
  save(destination,result)
 with concurrent.futures.ThreadPoolExecutor(max_workers=plan['threads']) as pool:
  # Do not let optional incidence measurements consume the main contrast budget first.
  for kind in ['individual_initial']:
   remaining=[t for t in plan['tasks'] if t['kind']==kind];futures=set()
   while remaining or futures:
    progressed=False
    for task in remaining[:]:
     if len(futures)>=plan['threads']:break
     if (DEST/'decisions'/(task['task_id']+'.json')).exists():remaining.remove(task);progressed=True;continue
     loaded=loaded_cache.get(task['frame_id'])
     if loaded is None:
      loaded=load_outputs(frames[task['frame_id']])
      if loaded is not None:loaded_cache[task['frame_id']]=loaded
     if loaded is None:continue
     futures.add(pool.submit(execute,task,loaded));remaining.remove(task);progressed=True
    if futures:
     done,futures=concurrent.futures.wait(futures,timeout=1,return_when=concurrent.futures.FIRST_COMPLETED)
     for f in done:f.result();completed+=1
    b=json.loads(budget.read_text());count=len(list((DEST/'decisions').glob('*.json')))
    save(DEST/'status-initial-incidence.json',{'phase':kind,'completed_task_files':count,'expected_tasks':len(plan['tasks']),'waiting_tasks':len(remaining),'charged_or_reserved':b['charged_or_reserved'],'cap':b['cap']})
    if time.monotonic()>deadline:break
    if not futures and not progressed:
     if b['charged_or_reserved']+0.012>b['cap']:break
     time.sleep(5)
   if time.monotonic()>deadline:break
 print(json.dumps({'decision_files':len(list((DEST/'decisions').glob('*.json'))),'expected_tasks':len(plan['tasks']),'budget':json.loads(budget.read_text())['charged_or_reserved']}))
if __name__=='__main__':main()
