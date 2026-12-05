"""Matched-role homogeneous/mixed supply from fresh initial answers, no inference calls."""
import collections,hashlib,json,os,pathlib,random,statistics
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');DEST=BASE/'five-milestone-measurement-v2'
def main():
 assert os.environ.get('SLURM_JOB_ID');plan=json.loads((DEST/'plan.remote.json').read_text());frames={f['frame_id']:f for f in plan['frames'] if f['metadata']['kind']=='individual_initial'};decisions=collections.defaultdict(dict)
 for t in plan['tasks']:
  if t['frame_id'] not in frames:continue
  p=DEST/'decisions'/(t['task_id']+'.json')
  if p.exists():
   for r in json.loads(p.read_text())['decisions']:decisions[t['frame_id']][r['id']]=r
 banks={};missing=0
 for fid,f in frames.items():
  m=f['metadata'];refs={r['id'] for r in plan['references'][m['issue']]['references']};rs=decisions[fid]
  low={rid for rid,r in rs.items() if r['full']};unknown=(refs-set(rs))|{rid for rid,r in rs.items() if r['unresolved']};banks[m['fold'],m['candidate']]=(low,low|unknown);missing+=len(unknown)
 rows=[]
 for fold,issue in enumerate(sorted(plan['references'])):
  rng=random.Random(20262118+fold);n=len(plan['references'][issue]['references']);values=collections.defaultdict(list)
  for _ in range(200):
   roles=rng.sample(range(16),10);a=set(rng.sample(roles,5));rosters={'mistral_only':['mistral:role-'+str(i).zfill(2) for i in roles], 'qwen_only':['qwen:role-'+str(i).zfill(2) for i in roles], 'mixed':[('mistral' if i in a else 'qwen')+':role-'+str(i).zfill(2) for i in roles]}
   for name,roster in rosters.items():
    low=set().union(*(banks[fold,c][0] for c in roster));high=set().union(*(banks[fold,c][1] for c in roster));values[name].append((len(low)/n,len(high)/n))
  for name,vs in values.items():rows.append({'fold':fold,'population':name,'draws':200,'lower_recall':statistics.mean(v[0] for v in vs),'upper_recall':statistics.mean(v[1] for v in vs)})
 summary=[]
 for name in ['mistral_only','qwen_only','mixed']:
  rs=[r for r in rows if r['population']==name];summary.append({'population':name,'mean_lower_recall':statistics.mean(r['lower_recall'] for r in rs),'mean_upper_recall':statistics.mean(r['upper_recall'] for r in rs)})
 (DEST/'fresh-family-supply.json').write_text(json.dumps({'rows':rows,'summary':summary,'unresolved_individual_decisions':missing,'new_API_calls':0,'interpretation':'Matched role indices and fixed population size; family-specific name assignments remain part of the configurations. Five development questions, not independent 200-draw replications.'},indent=2));print(json.dumps(summary))
if __name__=='__main__':main()
