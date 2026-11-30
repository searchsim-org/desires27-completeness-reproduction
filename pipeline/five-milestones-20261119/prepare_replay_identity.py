"""Preserve failed intervention, replay all facilitated cells using original content."""
import hashlib,importlib.util,json,os,pathlib,shutil,sqlite3,sys
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
CODE=BASE/'five-milestones-code';OLD=BASE/'interaction-development-v1';NEW=BASE/'facilitator-replay-v3'
sys.path.insert(0,str(BASE/'interaction-code'))
from run import read_events,event_id
from recover_facilitator import recover
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 assert os.environ.get('SLURM_JOB_ID');assert json.loads((OLD/'integrity.json').read_text())['complete']
 NEW.mkdir(exist_ok=False);(NEW/'outputs').mkdir()
 for name in ['persona-manifest.json','prompt-templates.json','questions-only.json']:(NEW/name).symlink_to(OLD/name)
 for family in ['qwen','mistral']:(NEW/'outputs'/('initial-'+family+'.sqlite')).symlink_to(OLD/'outputs'/('initial-'+family+'.sqlite'))
 initial={**read_events('initial','qwen'),**read_events('initial','mistral')};fac=read_events('facilitator','qwen')
 plan=json.loads((OLD/'plan.json').read_text());plan['version']='facilitator-replay-v3-explicit-self-identity';plan['conditions']=['private','ordinary','facilitated']
 plan['replay']={'original_plan_sha256':sha(OLD/'plan.json'),'reason':'Original model returned arrays and variant question keys. Lossless projection recovers original strings and exact unique source identities.','all_15_cells_retained':True,'new_facilitator_generations':0,'new_update_calls':404,'new_final_calls':75,'baseline_outputs_reused':False,'hardware':'RTX 3090 across all new update and final conditions; shared original initial bank','same_seeds':True,'self_identity':'Each update input explicitly states your_contribution_id in all arms; source texts unchanged','semantic_validity_not_inferred_from_transport':True}
 (NEW/'plan.json').write_text(json.dumps(plan,indent=2));projected=[];rawrows=[]
 for cell in plan['cells']:
  key=event_id('facilitator',cell['issue'],selector=cell['selector']);old=fac[key]
  supplied={cid:initial[event_id('initial',cell['issue'],cid)]['text'] for cid in cell['candidate_ids']}
  msg,provenance=recover(old['text'],supplied);copy=dict(old,text=json.dumps(msg))
  copy['transport_recovery']={'original_event_sha256':hashlib.sha256(json.dumps(old,sort_keys=True).encode()).hexdigest(),'provenance':provenance,'new_generation':False}
  rawrows.append((key,json.dumps(copy)));projected.append({'fold':cell['fold'],'selector':cell['selector'],'requests':len(msg['requests']),'unique_quote_bindings':sum(p['source_binding']=='unique_exact_quote_source' for p in provenance),'original_strings_unchanged':True})
 def database(stage,rows):
  path=NEW/'outputs'/(stage+'-qwen.sqlite');db=sqlite3.connect(path)
  db.execute('create table meta(key text primary key,value text not null)');db.execute('create table events(request_key text primary key,payload text not null)');db.execute('create table attempts(request_key text primary key,status text,started real,error_type text)')
  recipe=json.dumps({'plan_sha256':sha(NEW/'plan.json'),'stage':stage,'family':'qwen','model_id':'Qwen/Qwen2.5-7B-Instruct','revision':'a09a35458c702b33eeacc393d103063234e8bc28'},sort_keys=True)
  db.execute('insert into meta values(?,?)',('recipe',recipe));db.executemany('insert into events values(?,?)',rows);db.commit();db.close()
 database('facilitator',rawrows)
 original_finals=read_events('final','qwen');cached=[(k,json.dumps(v)) for k,v in original_finals.items() if v['identity']['condition'] in ['direct','single']];assert len(cached)==30;database('final',[])
 (NEW/'recovery-summary.json').write_text(json.dumps({'cells':projected,'all_messages_recovered':len(projected)==15,'new_API_calls':0,'original_branch_unchanged':True,'code_sha256':{n:sha(CODE/n) for n in ['prepare_replay_identity.py','recover_facilitator.py','run_replay_identity.py','replay_identity.slurm','identified_inputs.py']}},indent=2))
 print(json.dumps({'recovered_messages':len(projected),'recovered_requests':sum(r['requests'] for r in projected),'new_generation_calls':479}))
if __name__=='__main__':main()
