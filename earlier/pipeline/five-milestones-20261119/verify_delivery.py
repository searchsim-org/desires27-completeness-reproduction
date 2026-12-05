"""After bank closure, verify saved outputs and the exact information each procedure received."""
from study_prompts import prompt as _prompt
import hashlib,json,os,pathlib,sqlite3
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');NEW=BASE/'facilitator-replay-v3';OLD=BASE/'interaction-development-v1'
def key(stage,issue,candidate=None,selector=None,condition=None):return hashlib.sha256(json.dumps({'stage':stage,'issue':issue,'candidate':candidate,'selector':selector,'condition':condition},sort_keys=True).encode()).hexdigest()
def load(root,stage,family):
 db=sqlite3.connect('file:'+str(root/'outputs'/(stage+'-'+family+'.sqlite'))+'?mode=ro',uri=True);rs={k:(json.loads(v),v) for k,v in db.execute('select request_key,payload from events')};db.close();return rs
def main():
 assert os.environ.get('SLURM_JOB_ID');assert json.loads((NEW/'integrity.json').read_text())['complete']
 plan=json.loads((NEW/'plan.json').read_text());initial={**load(OLD,'initial','qwen'),**load(OLD,'initial','mistral')};updates={**load(NEW,'update','qwen'),**load(NEW,'update','mistral')};cells={(c['issue'],c['selector']):c for c in plan['cells']};receipt=json.loads((NEW/'pre-resume-receipt.remote.json').read_text());preserved=0
 for r in receipt:
  for k,h in r['event_sha256'].items():assert hashlib.sha256(updates[k][1].encode()).hexdigest()==h;preserved+=1
 checks={'private_only_own':0,'ordinary_full_roster':0,'facilitated_full_roster':0,'explicit_self_identity':0,'unchanged_initial_text':0}
 for k,(event,_) in updates.items():
  m=event['identity'];inputs=json.loads(event['prompt'].rsplit('\nInputs:\n',1)[1]);cid=m['candidate'];assert inputs['your_contribution_id']==cid;checks['explicit_self_identity']+=1
  if m['condition']=='private':assert set(inputs['contributions'])=={cid} and inputs['facilitator'] is None;checks['private_only_own']+=1
  else:
   cell=cells[m['issue'],m['selector']];assert set(inputs['contributions'])==set(cell['candidate_ids']);checks[m['condition']+'_full_roster']+=1
   if m['condition']=='ordinary':assert inputs['facilitator'] is None
   else:assert inputs['facilitator'] is not None
  for source,text in inputs['contributions'].items():assert text==initial[key('initial',m['issue'],source)][0]['text'];checks['unchanged_initial_text']+=1
 report={'saved_outputs_preserved_exactly':preserved,'checks':checks,'all_checks_passed':True,'new_API_calls':0,'source_text_exported':False}
 (NEW/'delivery-verification.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=='__main__':main()
