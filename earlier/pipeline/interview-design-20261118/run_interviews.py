"""Fixed development interviews only; no selection, debate, judging, or test access."""
from study_prompts import prompt as _prompt
import argparse,hashlib,json,os,pathlib,sqlite3,time

ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__')
OUT=ROOT/'interview-design-20261118'
PINS={
 'qwen':('Qwen/Qwen2.5-7B-Instruct','a09a35458c702b33eeacc393d103063234e8bc28','models--Qwen--Qwen2.5-7B-Instruct'),
 'mistral':('mistralai/Mistral-7B-Instruct-v0.3','c170c708c41dac9275d15a8fff4eca08d52bab71','models--mistralai--Mistral-7B-Instruct-v0.3')}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def prompt_for(question,candidate,manifest,templates):
 return (manifest['generation_notice']+'\nAssigned name: '+candidate['initial_display_name']+
  '\nAnalytical role: '+candidate['role']+'\nStandpoint brief: '+candidate['standpoint_brief']+
  '\nQuestion: '+question+'\n'+templates['templates']['interview'])
def run(family):
 assert os.environ.get('SLURM_JOB_ID'),'Remote Slurm execution only'
 freeze=json.loads((OUT/'interview-generation-freeze.json').read_text())
 for name,h in freeze['file_sha256'].items():assert sha(OUT/name)==h,'Frozen material changed'
 manifest=json.loads((OUT/'persona-manifest.json').read_text());templates=json.loads((OUT/'prompt-templates.json').read_text())
 old=ROOT/'full-rq-execution-20261105-v1';plan=json.loads((old/'prepared/rq5-calibration-plan.json').read_text())
 allowed=set(plan['calibration_issues']);assert len(allowed)==5
 assert sha(old/'prepared/rq5-calibration-plan.json')==freeze['calibration_plan_sha256']
 questions={}
 for line in (old/'prepared/questions-only.jsonl').read_text().splitlines():
  row=json.loads(line)
  if row['issue_sha256'] in allowed:
   assert hashlib.sha256(row['question'].encode()).hexdigest()==row['issue_sha256']
   questions[row['issue_sha256']]=row['question']
 assert set(questions)==allowed
 candidates=[c for c in manifest['candidates'] if c['family']==family];assert len(candidates)==16
 model_id,revision,folder=PINS[family]
 snapshot=pathlib.Path('__COMPLETENESS_MODEL_CACHE__')/folder/'snapshots'/revision
 assert snapshot.is_dir()
 directory=OUT/'interviews-v1'/family;directory.mkdir(parents=True,exist_ok=True)
 db=sqlite3.connect(directory/'generations.sqlite')
 db.execute('create table if not exists meta(key text primary key,value text not null)')
 db.execute('create table if not exists events(request_key text primary key,payload text not null)')
 db.execute('create table if not exists attempts(request_key text primary key,status text not null,started real not null,error_type text)')
 recipe=json.dumps({'freeze_sha256':sha(OUT/'interview-generation-freeze.json'),'model_id':model_id,'revision':revision,'family':family},sort_keys=True)
 previous=db.execute('select value from meta where key=?',('recipe',)).fetchone()
 if previous:assert previous[0]==recipe,'Resume recipe changed'
 db.execute('insert or ignore into meta values(?,?)',('recipe',recipe));db.commit()
 requests=[]
 for issue in sorted(allowed):
  for candidate in sorted(candidates,key=lambda c:c['candidate_id']):
   key=hashlib.sha256(json.dumps(['interview-v1',issue,candidate['candidate_id'],27]).encode()).hexdigest()
   if db.execute('select 1 from events where request_key=?',(key,)).fetchone():continue
   assert not db.execute('select 1 from attempts where request_key=?',(key,)).fetchone(),'Unresolved earlier attempt; no automatic resampling'
   requests.append((key,issue,candidate))
 if not requests:return
 import torch
 from transformers import AutoTokenizer,AutoModelForCausalLM
 assert torch.cuda.is_available()
 tokenizer=AutoTokenizer.from_pretrained(str(snapshot),local_files_only=True,padding_side='left')
 if tokenizer.pad_token_id is None:tokenizer.pad_token=tokenizer.eos_token
 start=time.monotonic()
 model=AutoModelForCausalLM.from_pretrained(str(snapshot),local_files_only=True,dtype=torch.bfloat16,device_map='cuda',attn_implementation='sdpa').eval()
 db.execute('insert or replace into meta values(?,?)',('model_load',json.dumps({'seconds':time.monotonic()-start,'gpu':torch.cuda.get_device_name(),'torch':torch.__version__})));db.commit()
 for index,(key,issue,candidate) in enumerate(requests):
  prompt=prompt_for(questions[issue],candidate,manifest,templates)
  rendered=tokenizer.apply_chat_template([{'role':'user','content':prompt}],tokenize=False,add_generation_prompt=True)
  encoded=tokenizer(rendered,add_special_tokens=False,return_tensors='pt');input_tokens=encoded['input_ids'].shape[1]
  assert input_tokens<=8192,'No input truncation'
  encoded={k:v.to('cuda') for k,v in encoded.items()};seed=int(key[:8],16)%(2**31);torch.manual_seed(seed)
  db.execute('insert into attempts values(?,?,?,?)',(key,'started',time.time(),None));db.commit();start=time.monotonic()
  try:
   with torch.inference_mode():generated=model.generate(**encoded,max_new_tokens=384,do_sample=True,temperature=.7,top_p=.9,pad_token_id=tokenizer.pad_token_id)
   ids=generated[0,input_tokens:].tolist();text=tokenizer.decode(ids,skip_special_tokens=True)
   payload={'issue':issue,'candidate_id':candidate['candidate_id'],'family':family,'phase':'interview','seed':seed,
    'prompt':prompt,'text':text,'input_tokens':input_tokens,'output_tokens':len(ids),'at_token_cap':len(ids)==384,
    'empty':not text.strip(),'elapsed_seconds':time.monotonic()-start,'slurm_job_id':os.environ['SLURM_JOB_ID'],
    'references_in_prompt':False,'test_issue':False,'scored':False}
   db.execute('insert into events values(?,?)',(key,json.dumps(payload)));db.execute('update attempts set status=? where request_key=?',('completed',key));db.commit()
  except Exception as error:
   db.execute('update attempts set status=?,error_type=? where request_key=?',('failed',type(error).__name__,key));db.commit();raise
  if (index+1)%10==0:print(json.dumps({'family':family,'completed_new':index+1,'planned_pending':len(requests)}),flush=True)
 rows=[json.loads(r[0]) for r in db.execute('select payload from events')];assert len(rows)==80
 summary={'family':family,'completed':len(rows),'expected':80,'empty':sum(r['empty'] for r in rows),
   'at_token_cap':sum(r['at_token_cap'] for r in rows),'input_tokens':sum(r['input_tokens'] for r in rows),
   'output_tokens':sum(r['output_tokens'] for r in rows),'generation_seconds':sum(r['elapsed_seconds'] for r in rows),
   'paid_API_calls':0,'scored':False,'raw_data_local':False,'test_issues_read_for_generation':0}
 (directory/'aggregate-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary));db.close()
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('family',choices=list(PINS));run(parser.parse_args().family)
