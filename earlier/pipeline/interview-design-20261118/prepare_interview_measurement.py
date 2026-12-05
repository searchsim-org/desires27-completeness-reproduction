"""Prepare the complete fixed interview bank remotely; no outcome scoring."""
from study_prompts import prompt as _prompt
import hashlib,json,os,pathlib,sqlite3
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__');OUT=ROOT/'interview-design-20261118'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 assert os.environ.get('SLURM_JOB_ID')
 integrity=json.loads((OUT/'interview-integrity.json').read_text());assert integrity['complete']
 packets=[];references={};source_hashes={}
 bank=ROOT/'additional-perspectives-20261105-01/subscription-full/match-packets'
 for family in ['qwen','mistral']:
  dbpath=OUT/'interviews-v1'/family/'generations.sqlite';source_hashes[family]=sha(dbpath)
  db=sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True)
  for key,payload in db.execute('select request_key,payload from events order by request_key'):
   r=json.loads(payload);issue=r['issue']
   if issue not in references:
    f=bank/(issue+'.json');o=json.loads(f.read_text());references[issue]={'question':o['question'],'references':[{'id':str(g['index']),'text':g['stance']} for g in o['human_groups'] if g['axis']=='position'],'sha256':sha(f)}
   ref=references[issue];pid=hashlib.sha256(('interview-annotation-v1|'+key).encode()).hexdigest()[:24]
   packets.append({'packet_id':pid,'private':{'candidate_id':r['candidate_id'],'issue':issue,'source_request_key':key},
    'public':{'packet_id':pid,'QUESTION':ref['question'],'SOURCE':r['text'],'references':ref['references']}})
  db.close()
 assert len(packets)==160 and len(references)==5
 # A spending stop must not follow the generation family's storage order.
 packets.sort(key=lambda p:p['packet_id'])
 rubricpath=ROOT/'matching-validation-20261105-v5/natural-development/effective-rubric.txt'
 original=rubricpath.read_text();semantic=original.split(_prompt('interview-design-20261118', 'prepare_interview_measurement.25.57'))[0]
 supplement=original[original.index('Natural development input contract.'):]
 rubric=semantic+'\n'+supplement
 transport=_prompt('interview-design-20261118', 'prepare_interview_measurement.28.11')
 dest=OUT/'interview-measurement-v1';dest.mkdir(exist_ok=False)
 with (dest/'packets.remote.json').open('x') as f:json.dump(packets,f)
 plan={'version':'interview-measurement-v1','packets':160,'reference_decisions_per_judge':sum(len(p['public']['references']) for p in packets),
  'rubric':rubric,'transport':transport,'original_rubric_sha256':sha(rubricpath),'source_databases_sha256':source_hashes,
  'reference_packets_sha256':{q:r['sha256'] for q,r in references.items()},'judges':['deepseek-flash','claude-sonnet-5-5'],
  'local_campaign_reserve_limits_usd':{'deepseek':2.5,'anthropic':2.5},'max_tokens':8192,
  'purpose':'Complete provisional calibration labels and uncertainty-aware ranking; does not inherit old native validation or clear untouched issues.',
  'no_tuning_or_semantic_retries':True,'selection':'all fixed interviews and all position references; no outcome-based exclusions',
  'packet_file_sha256':sha(dest/'packets.remote.json'),
  'worker_sha256':sha(OUT/'measure_interviews.py')}
 with (dest/'plan.json').open('x') as f:json.dump(plan,f,indent=2)
 summary={'packets':160,'questions':5,'candidates':32,'reference_decisions_per_judge':plan['reference_decisions_per_judge'],
  'judges':plan['judges'],'rubric_sha256':plan['original_rubric_sha256'],'provisional_only':True,'paid_calls':0}
 (dest/'preparation-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
if __name__=='__main__':main()
