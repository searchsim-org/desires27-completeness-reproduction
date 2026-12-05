"""One blinded automated premise audit of all 42 original clarification questions."""
from study_prompts import prompt as _prompt
import hashlib,json,os,pathlib,sqlite3,sys
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');NEW=BASE/'facilitator-replay-v1'
sys.path.insert(0,str(BASE.parent/'frontier-followup-20261117/code'))
from run import Client,reserve,parse_json
def event_id(stage,issue,candidate=None,selector=None,condition=None):return hashlib.sha256(json.dumps({'stage':stage,'issue':issue,'candidate':candidate,'selector':selector,'condition':condition},sort_keys=True).encode()).hexdigest()
def load(stage,family):
 db=sqlite3.connect('file:'+str(NEW/'outputs'/(stage+'-'+family+'.sqlite'))+'?mode=ro',uri=True);o={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')};db.close();return o
def main():
 assert os.environ.get('SLURM_JOB_ID');plan=json.loads((NEW/'plan.json').read_text());initial={**load('initial','qwen'),**load('initial','mistral')};fac=load('facilitator','qwen');public=[];expected={}
 for i,c in enumerate(plan['cells']):
  ids={cid:str(j) for j,cid in enumerate(c['candidate_ids'])};sources={ids[cid]:initial[event_id('initial',c['issue'],cid)]['text'] for cid in c['candidate_ids']}
  message=json.loads(fac[event_id('facilitator',c['issue'],selector=c['selector'])]['text']);requests=[]
  for j,r in enumerate(message['requests']):
   rid=str(i)+'-'+str(j);expected[rid]=(i,j);requests.append({'id':rid,'source_id':ids[r['contribution_id']],'source_quote':r['source_quote'],'question':r['clarification_question']})
  public.append({'case_id':str(i),'contributions':sources,'requests':requests})
 rubric=_prompt('five-milestones-20261119', 'audit_facilitator.17.8')
 prompt=rubric+'\nDATA:\n'+json.dumps(public);model='claude-sonnet-5-5';body={'model':model,'max_tokens':4096,'messages':[{'role':'user','content':prompt}],'output_config':{'effort':'low'}}
 amount=reserve(body,model);assert amount<.4,'Audit reservation exceeds remaining allowance'
 freeze={'requests':len(expected),'cases':15,'model':model,'reservation_usd':amount,'rubric':rubric,'script_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),'no_retries':True,'not_human_validation':True}
 with (NEW/'premise-audit-freeze.json').open('x') as f:json.dump(freeze,f,indent=2)
 client=Client()
 try:
  response=client.call(model,prompt,4096,'five-milestones:facilitator-premise-audit-v1');rows=parse_json(response['text'])['decisions'];mapped={r['id']:r for r in rows}
  assert len(rows)==len(mapped)==len(expected) and set(mapped)==set(expected)
  for r in rows:assert r['verdict'] in ['supported','introduced_premise','unclear'] and r['explanation'].strip()
  with (NEW/'premise-audit-decisions.remote.json').open('x') as f:json.dump(mapped,f)
  import collections
  summary={'complete':True,'requests':len(expected),'verdicts':dict(collections.Counter(r['verdict'] for r in rows)),
    'flagged_request_indices':[{'cell_index':expected[r['id']][0],'request_index':expected[r['id']][1],'verdict':r['verdict']} for r in rows if r['verdict']!='supported'],
    'cost_upper_usd':response['cost_upper_usd'],'automated_audit_only':True,'automatic_exclusion':False}
 except Exception as e:summary={'complete':False,'requests':len(expected),'error_type':type(e).__name__,'no_retry':True,'automated_audit_only':True}
 (NEW/'premise-audit-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
if __name__=='__main__':main()
