"""One blinded pass of rubric v2 on all 60 existing natural position-audit pairs."""
import collections,hashlib,json,os,pathlib,sys
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__');OUT=ROOT/'interview-design-20261118'
BASE=ROOT/'matching-validation-20261105-v5/natural-development'
sys.path.insert(0,str(ROOT/'frontier-followup-20261117/code'))
from run import Client,parse_json,reserve,provider
from check_rubric_v2 import RUBRIC

def main():
 assert os.environ.get('SLURM_JOB_ID')
 packet=BASE/'critic-packet.json';items=sorted([r for r in json.loads(packet.read_text())['items'] if r['target_reference']['axis']=='position'],key=lambda r:r['item_id'])
 assert len(items)==60 and len({r['item_id'] for r in items})==60
 plan={'version':'natural-position-v2-audit-v1','input_sha256':hashlib.sha256(packet.read_bytes()).hexdigest(),
  'rubric_sha256':hashlib.sha256(RUBRIC.encode()).hexdigest(),'selection':'All 60 position pairs in the pre-existing fixed five-development-issue audit; no outcome-based subsampling.',
  'judges':['deepseek-flash','claude-sonnet-5-5'],'batch_size':10,'campaign_reserve_limits_usd':{'anthropic':1.,'deepseek':.15},
  'old_labels_hidden':True,'no_semantic_retries':True,'interpretation':'Agreement with existing automated source-reviewed judgments, not human accuracy or independent truth.'}
 with (OUT/'natural-freeze.json').open('x') as f:json.dump(plan,f,indent=2)
 public=[{'id':str(i),'question':r['question'],'output':r['source'],'target':r['target_reference']['stance']} for i,r in enumerate(items)]
 client=Client();labels={};transport=[];spent={'anthropic':0.,'deepseek':0.}
 for judge in plan['judges']:
  labels[judge]={};prov=provider(judge)
  for start in range(0,60,10):
   chunk=public[start:start+10];prompt=RUBRIC+'\nDATA:\n'+json.dumps(chunk)
   body={'model':judge,'max_tokens':6000,'messages':[{'role':'user','content':prompt}]}
   if prov=='anthropic':body['output_config']={'effort':'low'}
   else:body['thinking']={'type':'disabled'}
   amount=reserve(body,judge)
   if spent[prov]+amount>plan['campaign_reserve_limits_usd'][prov]:raise RuntimeError('Bounded audit reservation ceiling')
   spent[prov]+=amount
   try:
    raw=client.call(judge,prompt,6000,'audit:natural-position-v2:'+str(start)+':'+judge)
    result=parse_json(raw['text'])['cases'];mapped={r['id']:r for r in result}
    assert len(result)==len(mapped)==len(chunk) and set(mapped)=={r['id'] for r in chunk}
    for p in chunk:
     r=mapped[p['id']];assert type(r['represented']) is bool and type(r['unclear']) is bool
     assert r['form'] in ['asserted','reported','opposed','none'] and isinstance(r['expressed_proposition'],str)
     if r['represented']:assert not r['unclear'] and isinstance(r['quote'],str) and r['quote'] and r['quote'] in p['output']
    labels[judge].update(mapped);transport.append({'judge':judge,'start':start,'state':'complete','cost_upper_usd':raw['cost_upper_usd']})
   except Exception as e:transport.append({'judge':judge,'start':start,'state':'unresolved','error_type':type(e).__name__})
 with (OUT/'natural-raw-decisions.remote.json').open('x') as f:json.dump(labels,f,indent=2)
 benchmark={};reviews=[]
 for i,item in enumerate(items):
  review=json.loads((BASE/'source-review'/(item['item_id']+'.json')).read_text())
  assert review['critic_packet_sha256']==plan['input_sha256']
  old={j:item['decisions'][j]['derived']['full_coverage'] for j in ['a','b']}
  consistent=all(review['judge_'+j]['assessment']=='consistent' for j in ['a','b']) and old['a']==old['b']
  if consistent:benchmark[str(i)]=old['a']
  reviews.append({'item_index':i,'old_a':old['a'],'old_b':old['b'],'old_source_review_consistent':consistent})
 summary=[]
 for judge,ls in labels.items():
  comparisons=[]
  for sid,old in benchmark.items():
   if sid in ls:
    r=ls[sid];comparisons.append({'item_index':int(sid),'old':old,'new':r['represented'],'unclear':r['unclear']})
  summary.append({'judge':judge,'measured':len(ls),'expected':60,'source_review_comparison_count':len(comparisons),
   'agreement':sum(not r['unclear'] and r['old']==r['new'] for r in comparisons),
   'old_positive_new_negative':sum(r['old'] and not r['new'] for r in comparisons),
   'old_negative_new_positive':sum(not r['old'] and r['new'] for r in comparisons),
   'unclear':sum(r['unclear'] for r in ls.values()),
   'disagreement_indices':[r['item_index'] for r in comparisons if r['unclear'] or r['old']!=r['new']]})
 a,b=plan['judges'];common=set(labels[a])&set(labels[b]);new_disagreements=[]
 for sid in sorted(common,key=int):
  x,y=labels[a][sid],labels[b][sid]
  if x['represented']!=y['represented'] or x['unclear'] or y['unclear']:new_disagreements.append(int(sid))
 report={'pairs':60,'stable_old_comparison_pairs':len(benchmark),'results':summary,'new_judge_common_pairs':len(common),
  'new_judge_disagreement_indices':new_disagreements,'old_pair_states':reviews,'transport':transport,
  'strict_two_judge_synthetic_gate_remains_failed':True,'natural_accuracy_established':False,'cleared_for_untouched':False}
 (OUT/'natural-summary.json').write_text(json.dumps(report,indent=2));print(json.dumps({'results':summary,'new_judge_disagreements':len(new_disagreements)}))
if __name__=='__main__':main()
