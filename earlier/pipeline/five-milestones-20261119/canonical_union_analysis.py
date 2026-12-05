"""Definition-aligned initial union and single-output endpoint retention accounting."""
from study_prompts import prompt as _prompt
import collections,hashlib,itertools,json,os,pathlib,statistics
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'five-milestone-measurement-v3'
def contribution_bounds(I,A,B,refs,mode):
 low=high=0
 for rid in refs:
  iv=[1] if rid in I[0] else [0,1] if rid in I[1] else [0]
  av=[1] if rid in A[0] else [0,1] if rid in A[1] else [0]
  bv=[1] if rid in B[0] else [0,1] if rid in B[1] else [0]
  vals=[(i if mode=='retained' else 1-i)*(a-b) for i,a,b in itertools.product(iv,av,bv)];low+=min(vals);high+=max(vals)
 return low,high
def main():
 assert os.environ.get('SLURM_JOB_ID');plan=json.loads((ROOT/'plan.remote.json').read_text());gen=json.loads((BASE/'facilitator-replay-v3/plan.json').read_text());frames={f['frame_id']:f for f in plan['frames']};decisions=collections.defaultdict(dict)
 for t in plan['tasks']:
  if frames[t['frame_id']]['metadata']['stage'].startswith('update_'):continue
  p=ROOT/'decisions'/(t['task_id']+'.json')
  if p.exists():
   for r in json.loads(p.read_text())['decisions']:assert r['id'] not in decisions[t['frame_id']];decisions[t['frame_id']][r['id']]=r
 sets={};index={};indiv={}
 for fid,f in frames.items():
  m=f['metadata'];refs={r['id'] for r in plan['references'][m['issue']]['references']};rs=decisions[fid];low={rid for rid,r in rs.items() if r['full']};unknown=(refs-set(rs))|{rid for rid,r in rs.items() if r['unresolved']};sets[fid]=(low,low|unknown)
  if m['kind']=='individual_initial':indiv[m['fold'],m['candidate']]=fid
  elif m['stage'].startswith('final_'):index[m['fold'],m['selector'],m['stage']]=fid
 initial={};coverage=[];flows=[];contrasts=[];singleton=[]
 for cell in gen['cells']:
  fold=cell['fold'];selector=cell['selector'];refs={r['id'] for r in plan['references'][cell['issue']]['references']};n=len(refs);agents=[sets[indiv[fold,cid]] for cid in cell['candidate_ids']];I=(set().union(*(a[0] for a in agents)),set().union(*(a[1] for a in agents)));initial[fold,selector]=I
  coverage.append({'fold':fold,'selector':selector,'stage':'initial_union','reference_count':n,'lower_recall':len(I[0])/n,'upper_recall':len(I[1])/n})
  singletons={rid for rid in refs if sum(rid in a[0] for a in agents)==sum(rid in a[1] for a in agents)==1}
  for condition in ['private','ordinary','facilitated','direct','single']:
   F=sets[index[fold,selector,'final_'+condition]];coverage.append({'fold':fold,'selector':selector,'stage':'final_'+condition,'reference_count':n,'lower_recall':len(F[0])/n,'upper_recall':len(F[1])/n})
   if condition in ['private','ordinary','facilitated']:
    flows.append({'fold':fold,'selector':selector,'condition':condition,'reference_count':n,'gained_lower':len(F[0]-I[1]),'gained_upper':len(F[1]-I[0]),'lost_lower':len(I[0]-F[1]),'lost_upper':len(I[1]-F[0]),'retained_lower':len(I[0]&F[0]),'retained_upper':len(I[1]&F[1])})
    singleton.append({'fold':fold,'selector':selector,'condition':condition,'certain_initial_singletons':len(singletons),'retained_lower':len(singletons&F[0]),'retained_upper':len(singletons&F[1])})
  A=sets[index[fold,selector,'final_facilitated']];B=sets[index[fold,selector,'final_ordinary']]
  retained=contribution_bounds(I,A,B,refs,'retained');new=contribution_bounds(I,A,B,refs,'new')
  contrasts.append({'fold':fold,'selector':selector,'reference_count':n,'retained_delta_lower_pp':100*retained[0]/n,'retained_delta_upper_pp':100*retained[1]/n,'initially_absent_delta_lower_pp':100*new[0]/n,'initially_absent_delta_upper_pp':100*new[1]/n})
 summary=[]
 for selector in ['random','top_individual','complementary']:
  for stage in ['initial_union','final_private','final_ordinary','final_facilitated','final_direct','final_single']:
   rs=[r for r in coverage if r['selector']==selector and r['stage']==stage];summary.append({'selector':selector,'stage':stage,'mean_lower_recall':statistics.mean(r['lower_recall'] for r in rs),'mean_upper_recall':statistics.mean(r['upper_recall'] for r in rs)})
 initial_comparisons=[]
 for other in ['random','top_individual']:
  rs=[]
  for fold,issue in enumerate(sorted(plan['references'])):
   n=len(plan['references'][issue]['references']);A=initial[fold,'complementary'];B=initial[fold,other];rs.append({'fold':fold,'lower_pp':100*(len(A[0])-len(B[1]))/n,'upper_pp':100*(len(A[1])-len(B[0]))/n})
  initial_comparisons.append({'comparator':other,'mean_lower_pp':statistics.mean(r['lower_pp'] for r in rs),'mean_upper_pp':statistics.mean(r['upper_pp'] for r in rs),'folds':rs})
 o={'summary':summary,'coverage':coverage,'initial_comparisons':initial_comparisons,'flows':flows,'retention_decomposition':contrasts,'singleton_retention':singleton,'initial_measurement':'Union of the same cached individual-output reference matches for all rosters; no direct rejudging of the pool.','final_measurement':'One final output matched under the same faithful-expression rules.','limitations':['The direct pooled judge failed consistency checks and remains a separate diagnostic.','Single-output semantic labels remain provisional; union fixes aggregation invariance, not semantic accuracy.',_prompt('five-milestones-20261119', 'canonical_union_analysis.47.603'),'Per-agent update incidence was not measured; trajectory-level pooled findings cannot establish discovery or echo mechanisms.'],'new_API_calls':0}
 (ROOT/'canonical-union-report.json').write_text(json.dumps(o,indent=2));print(json.dumps({'initial_comparisons':initial_comparisons,'canonical_summaries':len(summary)}))
if __name__=='__main__':main()
