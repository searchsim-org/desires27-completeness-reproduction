"""Recover intact serialized judgments only; preserve every original response."""
import collections,hashlib,json,re
from run import ROOT,write
cases={c['id']:c for c in json.loads((ROOT/'pilot-cases.json').read_text())}
ledger=json.loads((ROOT/'pilot-budget.json').read_text());summaries=[]
for key,entry in ledger['calls'].items():
 if entry['status']!='completed' or not entry['tag'].startswith('judge:'):continue
 _,cid,model,stage,judge=entry['tag'].split(':');name=cid+'-'+model+'-'+stage+'-'+judge+'.json'
 if (ROOT/'measurements'/name).exists():continue
 rawpath=ROOT/'calls'/(key+'.json');raw=json.loads(rawpath.read_text());text=raw['text'].strip();prefix=False
 if text.startswith('```'):text=text.split('\n',1)[1].rsplit('```',1)[0].strip()
 try:rows=json.loads(text)['decisions']
 except (ValueError,KeyError):
  rows=[];match=re.search(r'"decisions"\s*:\s*\[',text)
  if not match:continue
  cursor=match.end();decoder=json.JSONDecoder();prefix=True
  while cursor<len(text):
   while cursor<len(text) and text[cursor] in ' \n\r\t,':cursor+=1
   if cursor==len(text) or text[cursor]==']':break
   try:row,end=decoder.raw_decode(text,cursor)
   except ValueError:break
   if not isinstance(row,dict):break
   rows.append(row);cursor=end
 expected={x['id'] for x in cases[cid]['references']};ids=[r.get('id') for r in rows]
 missing=expected-set(ids);extra=set(ids)-expected;repair=None
 if len(missing)==len(extra)==1 and len(ids)==len(expected)==len(set(ids)):
  bad=next(iter(extra));good=next(iter(missing))
  if isinstance(bad,str) and len(bad)==len(good)==64 and sum(a!=b for a,b in zip(bad,good))==1:
   repair={'old_id':bad,'restored_id':good,'basis':'single-character difference; unique missing ID; complete one-to-one frame otherwise'}
   rows=[dict(r,id=good) if r['id']==bad else r for r in rows]
 gen=json.loads((ROOT/'generations'/(cid+'-'+model+'.json')).read_text())
 outputs=[gen['finals'][stage.removeprefix('final_')]] if stage.startswith('final_') else gen['sets'][stage]
 witnesses={str(i):r['text'] for i,r in enumerate(outputs)};grouped=collections.defaultdict(list)
 for row in rows:
  rid=row.get('id')
  if rid not in expected or row.get('status') not in ['full','partial','absent','unclear']:continue
  if row['status']=='full' and (row.get('output_id') not in witnesses or not isinstance(row.get('quote'),str) or not row['quote'] or row['quote'] not in witnesses[row['output_id']]):continue
  grouped[rid].append(row)
 valid=[rs[0] for rs in grouped.values() if all(r==rs[0] for r in rs)]
 unresolved=sorted(expected-{r['id'] for r in valid})
 dest=ROOT/'measurements-recovered'/name;dest.parent.mkdir(exist_ok=True)
 result={'valid_decisions':valid,'unresolved_reference_ids':unresolved,'complete_frame':not unresolved,'recovered_complete_json_prefix':prefix,'reference_id_repair':repair,'source_raw_sha256':hashlib.sha256(rawpath.read_bytes()).hexdigest(),'raw_original_unchanged':True,'semantic_retry':False,'missing_is_not_negative':True}
 if dest.exists():
  if json.loads(dest.read_text())!=result:raise ValueError('Existing recovery differs')
 else:
  with dest.open('x') as f:json.dump(result,f,indent=2)
 summaries.append({'judge':judge,'expected':len(expected),'intact_decisions':len(valid),'unresolved':len(unresolved),'id_repaired':repair is not None,'prefix_recovered':prefix})
write(ROOT/'recovery-summary.json',{'frames':summaries})
print(json.dumps(summaries))
