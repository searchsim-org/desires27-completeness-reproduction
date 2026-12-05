"""Bounded blind source-evidence audit; no original or revised labels shown."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,sys
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__');OUT=ROOT/'interview-design-20261118'
BASE=ROOT/'matching-validation-20261105-v5/natural-development'
sys.path.insert(0,str(ROOT/'frontier-followup-20261117/code'))
from run import Client,parse_json,reserve
RUBRIC=_prompt('interview-design-20261118', 'critic_natural.7.7')
def main():
 assert os.environ.get('SLURM_JOB_ID')
 packet=BASE/'critic-packet.json';items=sorted([r for r in json.loads(packet.read_text())['items'] if r['target_reference']['axis']=='position'],key=lambda r:r['item_id']);assert len(items)==60
 plan={'version':'blind-opus-source-audit-v1','sample':'all 60 position pairs; no outcome selection','model':'claude-opus-5-5','rubric':RUBRIC,
  'input_sha256':hashlib.sha256(packet.read_bytes()).hexdigest(),'maximum_campaign_reservation_usd':1.5,'prior_labels_hidden':True,
  'interpretation':'Third-model evidence audit, not a third independent model family, human validation, or automatic adjudication.'}
 with (OUT/'natural-critic-freeze.json').open('x') as f:json.dump(plan,f,indent=2)
 public=[{'id':str(i),'question':r['question'],'source':r['source'],'target':r['target_reference']['stance']} for i,r in enumerate(items)]
 client=Client();spent=0;labels={};transport=[];model=plan['model']
 for start in range(0,60,10):
  batch=public[start:start+10];prompt=RUBRIC+'\nDATA:\n'+json.dumps(batch)
  body={'model':model,'max_tokens':6000,'messages':[{'role':'user','content':prompt}],'output_config':{'effort':'low'}};cost=reserve(body,model)
  if spent+cost>1.5:raise RuntimeError('Source audit reservation cap')
  spent+=cost
  try:
   raw=client.call(model,prompt,6000,'audit:natural-source-critic-v1:'+str(start));rows=parse_json(raw['text'])['cases'];mapped={r['id']:r for r in rows}
   assert len(rows)==len(mapped)==len(batch) and set(mapped)=={r['id'] for r in batch}
   for p in batch:
    r=mapped[p['id']];assert r['verdict'] in ['faithful','not_faithful','unclear'] and r['explanation'].strip()
    if r['source_quote'] is not None:assert isinstance(r['source_quote'],str) and r['source_quote'] and r['source_quote'] in p['source']
    if r['verdict']=='faithful':assert r['source_quote'] and r['difference']=='none'
   labels.update(mapped);transport.append({'start':start,'state':'complete','cost_upper_usd':raw['cost_upper_usd']})
  except Exception as e:transport.append({'start':start,'state':'unresolved','error_type':type(e).__name__})
 with (OUT/'natural-critic-decisions.remote.json').open('x') as f:json.dump(labels,f,indent=2)
 revised=json.loads((OUT/'natural-raw-decisions.remote.json').read_text());before=json.loads((OUT/'natural-summary.json').read_text());old={str(r['item_index']):r for r in before['old_pair_states']}
 tables=[]
 for judge,rows in revised.items():
  cells=collections.Counter();changes=collections.Counter()
  for sid,r in rows.items():
   if sid not in labels:continue
   v=labels[sid]['verdict'];cells[str(r['represented'])+' / '+v]+=1
   if old[sid]['old_source_review_consistent'] and old[sid]['old_a']!=r['represented']:
    changes[('old_negative_new_positive' if r['represented'] else 'old_positive_new_negative')+' / '+v]+=1
  tables.append({'judge':judge,'revised_vs_critic':dict(cells),'changed_stable_pairs':dict(changes)})
 report={'measured':len(labels),'expected':60,'verdict_counts':dict(collections.Counter(r['verdict'] for r in labels.values())),
  'difference_counts':dict(collections.Counter(r['difference'] for r in labels.values())),'tables':tables,'transport':transport,
  'natural_accuracy_established':False,'automatic_adjudication':False,'cleared_for_untouched':False}
 (OUT/'natural-critic-summary.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=='__main__':main()
