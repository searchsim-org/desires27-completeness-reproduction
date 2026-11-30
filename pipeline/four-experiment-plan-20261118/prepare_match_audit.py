"""Freeze 300 development pairs without new labels; raw packets remain remote."""
import collections,hashlib,heapq,json,os,pathlib,sys
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/additional-perspectives-20261105-01')
OUT=BASE.parent/'four-experiment-plan-20261118'
sys.path.insert(0,str(BASE))
from reviewed_expression import load_reviewed_data
def rank(issue,aid,target):return hashlib.sha256(('four-experiments-audit-v1|'+issue+'|'+aid+'|'+str(target)).encode()).hexdigest()
def main():
 assert os.environ.get('SLURM_JOB_ID')
 OUT.mkdir(exist_ok=False)
 packets,originals,_,_=load_reviewed_data(BASE)
 pools=collections.defaultdict(list);lookup={};population=collections.Counter()
 for qi,p in enumerate(sorted(packets,key=lambda p:p['issue_sha256'])):
  groups=[g for g in p['human_groups'] if g['axis']=='position']
  for atom in p['query_atoms']:
   if atom['source_id'].startswith('synthetic-control-') or atom['axis']!='position':continue
   aid=atom['atom_id'];left=originals['a',aid];right=originals['b',aid]
   for g in groups:
    t=g['index'];a=t in left['covers'];b=t in right['covers'];uncertain=t in left['unclear_covers'] or t in right['unclear_covers']
    stratum='both_positive' if a and b else ('disagreement_or_unclear' if a!=b or uncertain else 'both_negative')
    key=rank(p['issue_sha256'],aid,t);population[qi,stratum]+=1;pools[stratum,qi].append(key)
    lookup[key]=(qi,p,atom,g,stratum,a,b)
 selected=[]
 for stratum in ['both_positive','disagreement_or_unclear','both_negative']:
  chosen=[]
  for qi in range(5):chosen+=heapq.nsmallest(20,pools[stratum,qi])
  remaining=sorted(k for qi in range(5) for k in pools[stratum,qi] if k not in set(chosen))
  chosen+=remaining[:100-len(chosen)]
  assert len(chosen)==100,'Insufficient stratum; do not fabricate or silently resample'
  selected+=chosen
 assert len(set(selected))==300
 public=[];private=[]
 for key in sorted(selected):
  qi,p,a,g,stratum,left,right=lookup[key]
  # Old judgments, strata, model/condition metadata, and original identities are hidden.
  public.append({'id':key[:24],'question':p['question'],'agent_unit':{'stance':a['stance'],'reason':a['reason'],'attribution':a['attribution']},
   'full_source':a['source_text'],'reference_position':g['stance']})
  private.append({'id':key[:24],'issue_index':qi,'stratum':stratum,'original_a':left,'original_b':right,'atom_id':a['atom_id'],'source_id':a['source_id'],'reference_group_id':g['group_id']})
 packetdir=OUT/'blind-packets';packetdir.mkdir()
 for start in range(0,300,10):
  (packetdir/(str(start//10).zfill(2)+'.json')).write_text(json.dumps({'pairs':public[start:start+10]},indent=2))
 (OUT/'private-pair-map.json').write_text(json.dumps(private,indent=2))
 summary={'version':'fixed-300-development-audit-v1','pairs':300,'packets':30,'selection':'Deterministic hash sample: 100 both-positive, 100 disagreement/unclear, 100 both-negative under original native atom judgments. Aim for 20 per issue/stratum; shortages filled within stratum by global hash order.',
  'axis':'position','development_issues':5,'sample_counts':[{'issue_index':i,'stratum':s,'sample':sum(r['issue_index']==i and r['stratum']==s for r in private),'population':population[i,s]} for i in range(5) for s in ['both_positive','disagreement_or_unclear','both_negative']],
  'annotation_route':'fully automated per user clarification; no human validation claim','new_labels':0,'new_generation':0,'paid_API_calls':0,
  'intended_assessment':'Separately assess agent-unit fidelity and full-source representation; retain qualifiers, attribution, exact evidence, and uncertainty. Freeze judging contract and cost before calls.',
  'interpretation':'Stratified diagnostic sample; unweighted agreement is not population accuracy or matcher precision/recall against truth.',
  'packet_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in packetdir.glob('*.json')},'code_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}
 (OUT/'preparation-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps({k:v for k,v in summary.items() if k!='packet_sha256'}))
if __name__=='__main__':main()
