"""Read only the already measured fresh starting sets; no live SQLite access."""
import collections,json,os,pathlib,statistics
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'five-milestone-measurement-v3'
assert os.environ.get('SLURM_JOB_ID');plan=json.loads((ROOT/'plan.remote.json').read_text());frames={f['frame_id']:f for f in plan['frames'] if f['metadata']['stage']=='initial_pool'};rows=[]
for fid,f in frames.items():
 expected={r['id'] for r in plan['references'][f['metadata']['issue']]['references']};got={};missing_tasks=0
 for task in plan['tasks']:
  if task['frame_id']!=fid:continue
  p=ROOT/'decisions'/(task['task_id']+'.json')
  if not p.exists():missing_tasks+=1;continue
  for r in json.loads(p.read_text())['decisions']:assert r['id'] not in got;got[r['id']]=r
 full={rid for rid,r in got.items() if r['full']};unknown=(expected-set(got))|{rid for rid,r in got.items() if r['unresolved']}
 rows.append({'fold':f['metadata']['fold'],'selector':f['metadata']['selector'],'references':len(expected),'covered':len(full),'unresolved':len(unknown),'lower':len(full)/len(expected),'upper':len(full|unknown)/len(expected),'missing_tasks':missing_tasks})
summary=[]
for selector in ['random','top_individual','complementary']:
 rs=[r for r in rows if r['selector']==selector];summary.append({'selector':selector,'mean_lower_recall':statistics.mean(r['lower'] for r in rs),'mean_upper_recall':statistics.mean(r['upper'] for r in rs)})
comparisons=[]
for other in ['random','top_individual']:
 pairs=[]
 for fold in range(5):
  a=next(r for r in rows if r['fold']==fold and r['selector']=='complementary');b=next(r for r in rows if r['fold']==fold and r['selector']==other)
  pairs.append({'fold':fold,'lower_pp':100*(a['lower']-b['upper']),'upper_pp':100*(a['upper']-b['lower'])})
 comparisons.append({'comparator':other,'mean_lower_pp':statistics.mean(r['lower_pp'] for r in pairs),'mean_upper_pp':statistics.mean(r['upper_pp'] for r in pairs),'folds':pairs})
o={'initial_only':True,'primary_comparisons_unchanged':True,'rows':rows,'summary':summary,'comparisons':comparisons,'unresolved':sum(r['unresolved'] for r in rows),'missing_tasks':sum(r['missing_tasks'] for r in rows),'interaction_outcomes_not_read':True,'new_API_calls':0,'interpretation':'Provisional single-family automated measurements; a joint topic/elicitation transfer check, not independent validation.'};(ROOT/'initial-readout.json').write_text(json.dumps(o,indent=2));print(json.dumps({k:v for k,v in o.items() if k not in ['rows']}))
