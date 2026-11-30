"""Recover intact JSON decisions, without new requests or semantic corrections."""
import collections, hashlib, json, os, pathlib, re
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__/frontier-followup-20261117')
OUT=ROOT/'three-tests-20261118'

def main():
 assert os.environ.get('SLURM_JOB_ID')
 ledger=json.loads((ROOT/'pilot-budget.json').read_text())
 cases=json.loads((ROOT/'pilot-cases.json').read_text())
 rows=[]
 for key,entry in ledger['calls'].items():
  if not entry['tag'].startswith('controls:production-null-v1:') or entry['status']!='completed':continue
  _,_,ci,kind,judge=entry['tag'].split(':');ci=int(ci);case=cases[ci]
  rawpath=ROOT/'calls'/(key+'.json');raw=json.loads(rawpath.read_text())
  text=raw['text'];marker=re.search(r'"decisions"\s*:\s*\[',text)
  records=[]
  if marker:
   cursor=marker.end();decoder=json.JSONDecoder()
   while cursor<len(text):
    while cursor<len(text) and text[cursor] in ' \t\n\r,':cursor+=1
    if cursor==len(text) or text[cursor]==']':break
    try:record,cursor=decoder.raw_decode(text,cursor)
    except ValueError:break
    if not isinstance(record,dict):break
    records.append(record)
  expected={r['id'] for r in case['references']};byid=collections.defaultdict(list)
  for r in records:
   if r.get('id') in expected and r.get('status') in ['full','partial','absent','unclear']:byid[r['id']].append(r)
  valid=[rs[0] for rs in byid.values() if len(rs)==1]
  positives=[r for r in valid if r['status']=='full']
  supplied=json.loads(raw['prompt'].split('\nOutputs: ',1)[1])
  witnessed=[r for r in positives if r.get('output_id') in supplied and isinstance(r.get('quote'),str) and r['quote'] and r['quote'] in supplied[r['output_id']]]
  rows.append({'case_index':ci,'dataset':case['dataset'],'control':kind,'judge':judge,'references':len(expected),
   'intact_decisions':len(valid),'unresolved_references':len(expected)-len(valid),
   'raw_full':len(positives),'witnessed_full':len(witnessed),'unclear':sum(r['status']=='unclear' for r in valid),
   'status_counts':dict(collections.Counter(r['status'] for r in valid)),
   'response_stop':raw['stop'],'raw_sha256':hashlib.sha256(rawpath.read_bytes()).hexdigest()})
 rows.sort(key=lambda r:(r['judge'],r['case_index'],r['control']))
 result={'rows':rows,'new_API_calls':0,'originals_unchanged':True,'complete_frames':sum(r['unresolved_references']==0 for r in rows),'expected_frames':32,'missing_is_not_negative':True}
 (OUT/'controls-recovered-summary.json').write_text(json.dumps(result,indent=2))
 print(json.dumps({k:v for k,v in result.items() if k!='rows'}))

if __name__=='__main__':main()
