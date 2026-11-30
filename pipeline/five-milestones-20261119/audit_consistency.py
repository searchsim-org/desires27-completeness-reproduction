"""Bounded blinded source check of invariant failures; no score replacement."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,sqlite3,sys
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'five-milestone-measurement-v3'
sys.path.insert(0,str(BASE.parent/'frontier-followup-20261117/code'));from run import Client,reserve,parse_json
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
def main():
 assert os.environ.get('SLURM_JOB_ID');plan=json.loads((ROOT/'plan.remote.json').read_text());decisions=collections.defaultdict(dict);frames={f['frame_id']:f for f in plan['frames']}
 for t in plan['tasks']:
  if frames[t['frame_id']]['metadata']['stage'] not in ['initial_pool','individual_initial']:continue
  p=ROOT/'decisions'/(t['task_id']+'.json')
  if p.exists():
   for r in json.loads(p.read_text())['decisions']:decisions[t['frame_id']][r['id']]=r
 groups={}
 for fid,f in frames.items():
  if f['metadata']['stage']=='individual_initial':groups[f['metadata']['fold'],f['metadata']['candidate']]=fid
 generation=json.loads((BASE/'facilitator-replay-v3/plan.json').read_text());options=collections.defaultdict(dict)
 for cell in generation['cells']:
  pool=next(f for f in frames.values() if f['metadata']['stage']=='initial_pool' and f['metadata']['fold']==cell['fold'] and f['metadata']['selector']==cell['selector']);negative={rid for rid,r in decisions[pool['frame_id']].items() if not r['full'] and not r['unresolved']}
  for candidate in cell['candidate_ids']:
   fid=groups[cell['fold'],candidate]
   for rid,r in decisions[fid].items():
    if r['full'] and rid in negative:options[cell['fold']][(fid,rid)]=frames[fid]
 picked=[]
 for fold in range(5):
  ranked=sorted(options[fold].items(),key=lambda kv:digest(['consistency-audit',fold,kv[0]]));picked.extend((fold,k,f) for k,f in ranked[:2])
 public=[];expected={}
 for fold,(fid,rid),frame in picked:
  pointer=frame['sources'][0];db=sqlite3.connect('file:'+pointer['path']+'?mode=ro',uri=True);source=json.loads(db.execute('select payload from events where request_key=?',(pointer['key'],)).fetchone()[0])['text'];db.close();issue=frame['metadata']['issue'];target=next(r['text'] for r in plan['references'][issue]['references'] if r['id']==rid);tid=digest(['consistency-source',fid,rid])[:24]
  public.append({'id':tid,'question':plan['references'][issue]['question'],'source':source,'target':target});expected[tid]={'fold':fold,'source':source}
 rubric=_prompt('five-milestones-20261119', 'audit_consistency.30.8')
 model='claude-sonnet-5-5';prompt=rubric+'\nDATA:\n'+json.dumps(sorted(public,key=lambda p:p['id']));body={'model':model,'max_tokens':1536,'messages':[{'role':'user','content':prompt}],'output_config':{'effort':'low'}};amount=reserve(body,model)
 freeze={'sample':_prompt('five-milestones-20261119', 'audit_consistency.32.18'),'items':len(public),'rubric':rubric,'maximum_reservation_usd':.07,'reservation':amount,'no_score_replacement':True,'not_accuracy_estimate':True,'all_raw_records_preserved':True}
 with (ROOT/'consistency-audit-freeze.json').open('x') as f:json.dump(freeze,f,indent=2)
 if amount>.07:result={'complete':False,'reason':'Reservation above .07; no request sent.'}
 else:
  try:
   response=Client().call(model,prompt,1536,'five-milestones:consistency-source-audit-v1');rows=parse_json(response['text'])['decisions'];byid={r['id']:r for r in rows};assert len(rows)==len(byid)==len(expected) and set(byid)==set(expected)
   for r in rows:
    assert r['verdict'] in ['faithful','not_faithful','unclear']
    if r['verdict']=='faithful':assert r['quote'] and r['quote'] in expected[r['id']]['source']
   (ROOT/'consistency-audit-decisions.remote.json').write_text(json.dumps(byid,indent=2));result={'complete':True,'items':len(rows),'verdicts':dict(collections.Counter(r['verdict'] for r in rows)),'cost_upper_usd':response['cost_upper_usd'],'no_score_replacement':True,'human_validation':False}
  except Exception as e:result={'complete':False,'error_type':type(e).__name__,'no_retry':True}
 (ROOT/'consistency-audit-summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':main()
