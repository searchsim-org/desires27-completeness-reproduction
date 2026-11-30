"""One bounded blinded second-family check of the facilitated/ordinary contrasts."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,sqlite3,sys
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');DEST=BASE/'five-milestone-measurement-v3';NEW=BASE/'facilitator-replay-v3'
sys.path.insert(0,str(BASE.parent/'frontier-followup-20261117/code'))
from run import Client,reserve,parse_json
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
def main():
 assert os.environ.get('SLURM_JOB_ID');plan=json.loads((DEST/'plan.remote.json').read_text());generation=json.loads((NEW/'plan.json').read_text())
 frames={(f['metadata']['fold'],f['metadata'].get('selector'),f['metadata']['stage']):f for f in plan['frames'] if f['metadata']['kind']=='primary'}
 primary={}
 for task in plan['tasks']:
  f=DEST/'decisions'/(task['task_id']+'.json')
  if f.exists():
   o=json.loads(f.read_text())
   for r in o['decisions']:primary[task['frame_id'],r['id']]=r
 cells=sorted(generation['cells'],key=lambda c:digest(['audit-cell',c['fold'],c['selector']]))
 base=[]
 for fold in range(5):base.append(next(c for c in cells if c['fold']==fold))
 chosen=base+[c for c in cells if c not in base][:5]
 db=sqlite3.connect('file:'+str(NEW/'outputs/final-qwen.sqlite')+'?mode=ro',uri=True);events={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')};db.close()
 def build(selected):
  public=[];expected={}
  for cell in selected:
   issue=cell['issue'];refs={r['id']:r['text'] for r in plan['references'][issue]['references']};a=frames[cell['fold'],cell['selector'],'final_facilitated'];b=frames[cell['fold'],cell['selector'],'final_ordinary']
   aa={rid for rid in refs if primary.get((a['frame_id'],rid),{}).get('full')};bb={rid for rid in refs if primary.get((b['frame_id'],rid),{}).get('full')}
   picked=[]
   for candidates in [aa-bb,bb-aa,set(refs)-(aa^bb)]:
    options=sorted(candidates-set(picked),key=lambda rid:digest(['audit-reference',issue,rid]))
    if options:picked.append(options[0])
   for rid in sorted(set(refs)-set(picked),key=lambda rid:digest(['audit-reference',issue,rid])):
    if len(picked)==3:break
    picked.append(rid)
   for condition,frame in [('facilitated',a),('ordinary',b)]:
    key=digest({'stage':'final','issue':issue,'candidate':None,'selector':cell['selector'],'condition':condition});source=events[key]['text'];targets=[]
    for rid in picked:
     tid=digest(['audit-target',cell['fold'],cell['selector'],condition,rid])[:24];targets.append({'id':tid,'text':refs[rid]});old=primary.get((frame['frame_id'],rid))
     expected[tid]={'fold':cell['fold'],'selector':cell['selector'],'condition':condition,'reference_id':rid,'primary_full':old['full'] if old and not old['unresolved'] else None,'source':source}
    public.append({'id':digest(['audit-source',key])[:16],'question':plan['references'][issue]['question'],'source':source,'targets':targets})
  return sorted(public,key=lambda p:p['id']),expected
 rubric=_prompt('five-milestones-20261119', 'audit_contrasts_identity.40.8')
 model='claude-sonnet-5-5'
 while True:
  public,expected=build(chosen);prompt=rubric+'\nDATA:\n'+json.dumps(public);body={'model':model,'max_tokens':4096,'messages':[{'role':'user','content':prompt}],'output_config':{'effort':'low'}};amount=reserve(body,model)
  if amount<=.30:break
  if len(chosen)<=5:
   (DEST/'contrast-audit-summary.json').write_text(json.dumps({'complete':False,'reason':'Bounded reservation above .30; no API request made.'}));return
  chosen.pop()
 freeze={'cells':len(chosen),'pairs':len(expected),'all_five_questions_represented':True,'reservation_ceiling_usd':.30,'actual_reservation':amount,
  'selection':_prompt('five-milestones-20261119', 'audit_contrasts_identity.49.14'),
  'rubric':rubric,'code_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),'not_accuracy_estimate':True,'no_label_replacement':True}
 with (DEST/'contrast-audit-freeze.json').open('x') as f:json.dump(freeze,f,indent=2)
 try:
  response=Client().call(model,prompt,4096,'five-milestones:blinded-contrast-audit-v1');rows=parse_json(response['text'])['decisions'];byid={r['id']:r for r in rows};assert len(rows)==len(byid)==len(expected) and set(byid)==set(expected)
  counts=collections.Counter();flags=[]
  for tid,r in byid.items():
   assert r['verdict'] in ['faithful','not_faithful','unclear']
   if r['quote'] is not None:assert r['quote'] and r['quote'] in expected[tid]['source']
   if r['verdict']=='faithful':assert r['quote']
   old=expected[tid]['primary_full'];counts[str(old)+' / '+r['verdict']]+=1
   if old is not None and (r['verdict']=='unclear' or (r['verdict']=='faithful')!=old):flags.append({k:v for k,v in expected[tid].items() if k not in ['source','reference_id']})
  (DEST/'contrast-audit-decisions.remote.json').write_text(json.dumps(byid,indent=2))
  result={'complete':True,'cells':len(chosen),'pairs':len(expected),'agreement_table':dict(counts),'disagreement_metadata':flags,'cost_upper_usd':response['cost_upper_usd'],'human_validation':False,'primary_labels_replaced':False,'population_accuracy_estimate':False}
 except Exception as e:result={'complete':False,'error_type':type(e).__name__,'no_retry':True}
 (DEST/'contrast-audit-summary.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='disagreement_metadata'}))
if __name__=='__main__':main()
