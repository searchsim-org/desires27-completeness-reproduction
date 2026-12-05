"""Remote staged, cached GPU generation for the fixed development experiment."""
from study_prompts import prompt as _prompt
import argparse,hashlib,json,os,pathlib,sqlite3,time
from facilitator_contract import validate_message,treatment_inputs
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118/interaction-development-v1')
PINS={'qwen':('Qwen/Qwen2.5-7B-Instruct','a09a35458c702b33eeacc393d103063234e8bc28','models--Qwen--Qwen2.5-7B-Instruct'),
 'mistral':('mistralai/Mistral-7B-Instruct-v0.3','c170c708c41dac9275d15a8fff4eca08d52bab71','models--mistralai--Mistral-7B-Instruct-v0.3')}
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dbpath(stage,family):return ROOT/'outputs'/(stage+'-'+family+'.sqlite')
def read_events(stage,family):
 path=dbpath(stage,family);assert path.exists(),'Stage dependency incomplete'
 db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);result={r[0]:json.loads(r[1]) for r in db.execute('select request_key,payload from events')};db.close();return result
def event_id(stage,issue,candidate=None,selector=None,condition=None):
 return digest({'stage':stage,'issue':issue,'candidate':candidate,'selector':selector,'condition':condition})
def prompt_identity(c,manifest):
 return manifest['generation_notice']+'\nAssigned name: '+c['initial_display_name']+'\nAnalytical role: '+c['role']+'\nStandpoint brief: '+c['standpoint_brief']
def parse_facilitator(text,contributions):
 try:
  t=text.strip()
  if t.startswith('```'):t=t.split('\n',1)[1].rsplit('```',1)[0].strip()
  message=json.loads(t);check=validate_message(message,contributions)
  return message,dict(check,compliant=True,fallback=False)
 except (ValueError,KeyError,TypeError):
  return {'requests':[]},{'mechanical_provenance_passed':False,'semantic_audit_required':True,'compliant':False,'fallback':True}
def main(stage,family):
 assert os.environ.get('SLURM_JOB_ID')
 plan=json.loads((ROOT/'plan.json').read_text())
 for name,h in plan['code_sha256'].items():assert sha(pathlib.Path(__file__).with_name(name))==h
 for name,h in plan['source_material_sha256'].items():assert sha(ROOT/name)==h
 manifest=json.loads((ROOT/'persona-manifest.json').read_text());candidates={c['candidate_id']:c for c in manifest['candidates']}
 templates=json.loads((ROOT/'prompt-templates.json').read_text())['templates']
 assert templates['private_update']==templates['ordinary_update']==templates['facilitated_update']
 questions={q['issue_sha256']:q['question'] for q in json.loads((ROOT/'questions-only.json').read_text())};assert set(questions)==set(plan['allowed_issues'])
 if stage in ['facilitator','final']:assert family=='qwen'
 model_id,revision,folder=PINS[family]
 ROOT.joinpath('outputs').mkdir(exist_ok=True)
 db=sqlite3.connect(dbpath(stage,family));db.execute('create table if not exists meta(key text primary key,value text not null)');db.execute('create table if not exists events(request_key text primary key,payload text not null)');db.execute('create table if not exists attempts(request_key text primary key,status text,started real,error_type text)')
 recipe=json.dumps({'plan_sha256':sha(ROOT/'plan.json'),'stage':stage,'family':family,'model_id':model_id,'revision':revision},sort_keys=True)
 old=db.execute('select value from meta where key=?',('recipe',)).fetchone()
 if old:assert old[0]==recipe
 db.execute('insert or ignore into meta values(?,?)',('recipe',recipe));db.commit()
 model=tokenizer=None
 def generate(identity,prompt,cap,seed_key,metadata):
  nonlocal model,tokenizer
  key=digest(identity);old=db.execute('select payload from events where request_key=?',(key,)).fetchone()
  if old:return json.loads(old[0])
  assert not db.execute('select 1 from attempts where request_key=?',(key,)).fetchone(),'Unresolved prior attempt; no automatic resampling'
  import torch
  if model is None:
   from transformers import AutoTokenizer,AutoModelForCausalLM
   assert torch.cuda.is_available();snapshot=pathlib.Path('__COMPLETENESS_MODEL_CACHE__')/folder/'snapshots'/revision;assert snapshot.is_dir()
   start=time.monotonic();tokenizer=AutoTokenizer.from_pretrained(str(snapshot),local_files_only=True,padding_side='left')
   if tokenizer.pad_token_id is None:tokenizer.pad_token=tokenizer.eos_token
   model=AutoModelForCausalLM.from_pretrained(str(snapshot),local_files_only=True,dtype=torch.bfloat16,device_map='cuda',attn_implementation='sdpa').eval()
   db.execute('insert or replace into meta values(?,?)',('model_load',json.dumps({'seconds':time.monotonic()-start,'gpu':torch.cuda.get_device_name(),'torch':torch.__version__})));db.commit()
  rendered=tokenizer.apply_chat_template([{'role':'user','content':prompt}],tokenize=False,add_generation_prompt=True)
  inputs=tokenizer(rendered,add_special_tokens=False,return_tensors='pt');n=inputs['input_ids'].shape[1];assert n<=plan['max_input_tokens'],'No silent input truncation'
  inputs={k:v.to('cuda') for k,v in inputs.items()};seed=int(digest(seed_key)[:8],16)%(2**31);torch.manual_seed(seed)
  db.execute('insert into attempts values(?,?,?,?)',(key,'started',time.time(),None));db.commit();start=time.monotonic()
  try:
   with torch.inference_mode():output=model.generate(**inputs,max_new_tokens=cap,do_sample=True,temperature=.7,top_p=.9,pad_token_id=tokenizer.pad_token_id)
   ids=output[0,n:].tolist();text=tokenizer.decode(ids,skip_special_tokens=True)
   result={'request_key':key,'identity':identity,'text':text,'prompt':prompt,'seed':seed,'input_tokens':n,'output_tokens':len(ids),'cap':cap,'at_cap':len(ids)==cap,'empty':not text.strip(),'seconds':time.monotonic()-start,'metadata':metadata,'slurm_job_id':os.environ['SLURM_JOB_ID'],'references_used':False}
   db.execute('insert into events values(?,?)',(key,json.dumps(result)));db.execute('update attempts set status=? where request_key=?',('completed',key));db.commit();return result
  except Exception as error:
   db.execute('update attempts set status=?,error_type=? where request_key=?',('failed',type(error).__name__,key));db.commit();raise
 if stage=='initial':
  for issue in sorted(questions):
   for cid,c in sorted(candidates.items()):
    if c['family']!=family:continue
    identity={'stage':'initial','issue':issue,'candidate':cid,'selector':None,'condition':None}
    prompt=prompt_identity(c,manifest)+'\nQuestion: '+questions[issue]+'\n'+templates['fresh_initial']
    generate(identity,prompt,256,['fresh-v1',issue,cid],{'candidate_id':cid,'issue':issue})
 else:
  initials={**read_events('initial','qwen'),**read_events('initial','mistral')};assert len(initials)==160
  def starting(cell):return {cid:initials[event_id('initial',cell['issue'],cid)]['text'] for cid in cell['candidate_ids']}
  if stage=='facilitator':
   for cell in plan['cells']:
    issue=cell['issue'];selector=cell['selector'];supplied=starting(cell)
    identity={'stage':'facilitator','issue':issue,'candidate':None,'selector':selector,'condition':None}
    prompt='Question: '+questions[issue]+'\n'+templates['facilitator']+'\nInitial contributions:\n'+json.dumps(supplied)
    generate(identity,prompt,512,['facilitator-v1',issue,selector],{'issue':issue,'selector':selector})
  elif stage=='update':
   facilitator=read_events('facilitator','qwen');assert len(facilitator)==15
   for cell in plan['cells']:
    issue=cell['issue'];selector=cell['selector'];supplied=starting(cell)
    message,check=parse_facilitator(facilitator[event_id('facilitator',issue,selector=selector)]['text'],supplied)
    for condition in plan['conditions']:
     for cid in cell['candidate_ids']:
      if candidates[cid]['family']!=family:continue
      actual_selector=None if condition=='private' else selector
      identity={'stage':'update','issue':issue,'candidate':cid,'selector':actual_selector,'condition':condition}
      inputs=treatment_inputs(supplied,cid,condition,message if condition=='facilitated' else None)
      prompt=prompt_identity(candidates[cid],manifest)+'\nQuestion: '+questions[issue]+'\n'+templates['ordinary_update']+'\nInputs:\n'+json.dumps(inputs)
      # Common seeds across interaction conditions; private identical prompts share outputs.
      generate(identity,prompt,256,['update-v1',issue,cid],{'issue':issue,'candidate_id':cid,'condition':condition,'facilitator_check':check if condition=='facilitated' else None})
  elif stage=='final':
   updates={**read_events('update','qwen'),**read_events('update','mistral')}
   for cell in plan['cells']:
    issue=cell['issue'];selector=cell['selector'];supplied=starting(cell)
    for condition in plan['conditions']+['direct','single']:
     identity={'stage':'final','issue':issue,'candidate':None,'selector':selector,'condition':condition}
     if condition=='single':
      briefs=[{k:candidates[cid][k] for k in ['role','standpoint_brief','initial_display_name']} for cid in cell['candidate_ids']]
      prompt=manifest['generation_notice']+'\nQuestion: '+questions[issue]+'\n'+templates['single_call']+'\nRoles and briefs:\n'+json.dumps(briefs)
     else:
      if condition=='direct':contributions=supplied
      else:contributions={cid:updates[event_id('update',issue,cid,None if condition=='private' else selector,condition)]['text'] for cid in cell['candidate_ids']}
      prompt='Question: '+questions[issue]+'\n'+templates['final_synthesis']+'\nContributions:\n'+json.dumps(contributions)
     generate(identity,prompt,768,['final-v1',issue,selector],{'issue':issue,'selector':selector,'condition':condition})
  else:raise ValueError('Unknown stage')
 rows=[json.loads(r[0]) for r in db.execute('select payload from events')]
 summary={'stage':stage,'family':family,'physical_calls':len(rows),'empty':sum(r['empty'] for r in rows),'at_cap':sum(r['at_cap'] for r in rows),'input_tokens':sum(r['input_tokens'] for r in rows),'output_tokens':sum(r['output_tokens'] for r in rows),'generation_seconds':sum(r['seconds'] for r in rows),'paid_API_calls':0}
 (ROOT/('summary-'+stage+'-'+family+'.json')).write_text(json.dumps(summary,indent=2));print(json.dumps(summary));db.close()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('stage',choices=['initial','facilitator','update','final']);p.add_argument('family',choices=list(PINS));a=p.parse_args();main(a.stage,a.family)
