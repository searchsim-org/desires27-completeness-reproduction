"""Fixed development comparisons, mechanism ledger, and uncertainty bounds."""
import collections,hashlib,json,os,pathlib,statistics
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');DEST=BASE/'five-milestone-measurement-v3'
def contrast(a,b,n):return {'lower_pp':100*(len(a[0])-len(b[1]))/n,'upper_pp':100*(len(a[1])-len(b[0]))/n}
def difference(a,b):return len(a[0]-b[1]),len(a[1]-b[0])
def intersect(a,b):return len(a[0]&b[0]),len(a[1]&b[1])
def main():
 assert os.environ.get('SLURM_JOB_ID');plan=json.loads((DEST/'plan.remote.json').read_text());assert hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()==plan['code_sha256']['analyze_identity.py']
 frames={f['frame_id']:f for f in plan['frames']};decisions=collections.defaultdict(dict);tasks=collections.defaultdict(list)
 for t in plan['tasks']:tasks[t['frame_id']].append(t)
 for tid,frame in frames.items():
  for t in tasks[tid]:
   p=DEST/'decisions'/(t['task_id']+'.json')
   if not p.exists():continue
   o=json.loads(p.read_text())
   for r in o['decisions']:
    assert r['id'] not in decisions[tid];decisions[tid][r['id']]=r
 sets={};coverage=[];missing=collections.Counter()
 for fid,f in frames.items():
  refs={r['id'] for r in plan['references'][f['metadata']['issue']]['references']};rs=decisions[fid];assert set(rs)<=refs
  low={rid for rid,r in rs.items() if r['full']};unknown=(refs-set(rs))|{rid for rid,r in rs.items() if r['unresolved']};sets[fid]=(low,low|unknown)
  coverage.append({k:v for k,v in f['metadata'].items() if k!='issue'}|{'reference_count':len(refs),'full':len(low),'unresolved':len(unknown),'recall_lower':len(low)/len(refs),'recall_upper':len(low|unknown)/len(refs)})
  missing[f['metadata']['kind']]+=len(unknown)
 index={}
 individuals={}
 for fid,f in frames.items():
  m=f['metadata']
  if m['kind']=='primary':index[m['fold'],m['selector'],m['stage']]=fid
  else:individuals[m['issue'],m['candidate']]=fid
 n_by_fold={f['metadata']['fold']:len(plan['references'][f['metadata']['issue']]['references']) for f in frames.values()}
 def cell(fold,selector,stage):return sets[index[fold,selector,stage]]
 pairs=[]
 for fold in range(5):
  n=n_by_fold[fold]
  for other in ['random','top_individual']:
   pairs.append({'fold':fold,'comparison':'initial_complementary_minus_'+other,**contrast(cell(fold,'complementary','initial_pool'),cell(fold,other,'initial_pool'),n)})
  for selector in ['complementary','top_individual','random']:
   for a,b in [('final_facilitated','final_ordinary'),('final_facilitated','final_private'),('final_ordinary','final_private'),('final_facilitated','final_direct'),('final_facilitated','final_single'),('final_ordinary','final_single'),('update_facilitated','update_ordinary')]:
    pairs.append({'fold':fold,'selector':selector,'comparison':a+'_minus_'+b,**contrast(cell(fold,selector,a),cell(fold,selector,b),n)})
 ledger=[];singleton=[];set_audit=[];generation_plan=json.loads((BASE/'interaction-development-v1/plan.json').read_text())
 for c in generation_plan['cells']:
  fold=c['fold'];selector=c['selector'];I=cell(fold,selector,'initial_pool');refs={r['id'] for r in plan['references'][c['issue']]['references']}
  individual=[sets[individuals[c['issue'],cid]] for cid in c['candidate_ids']]
  union_individual=(set().union(*(a[0] for a in individual)),set().union(*(a[1] for a in individual)))
  pool_extra=difference(I,union_individual);individual_extra=difference(union_individual,I)
  set_audit.append({'fold':fold,'selector':selector,'pool_only_lower':pool_extra[0],'pool_only_upper':pool_extra[1],
    'individual_union_only_lower':individual_extra[0],'individual_union_only_upper':individual_extra[1]})
  exact_singletons={rid for rid in refs if sum(rid in a[0] for a in individual)==sum(rid in a[1] for a in individual)==1}
  for condition in ['private','ordinary','facilitated']:
   U=cell(fold,selector,'update_'+condition);F=cell(fold,selector,'final_'+condition)
   row={'fold':fold,'selector':selector,'condition':condition,'reference_count':len(refs)}
   for name,v in [('final_gained',difference(F,I)),('initial_lost',difference(I,F)),('initial_retained',intersect(I,F)),('interaction_gained',difference(U,I)),('interaction_lost',difference(I,U)),('synthesis_lost',difference(U,F)),('synthesis_added',difference(F,U))]:row[name+'_lower'],row[name+'_upper']=v
   ledger.append(row);singleton.append({'fold':fold,'selector':selector,'condition':condition,'certain_initial_singletons':len(exact_singletons),'update_survived_lower':len(exact_singletons&U[0]),'update_survived_upper':len(exact_singletons&U[1]),'final_survived_lower':len(exact_singletons&F[0]),'final_survived_upper':len(exact_singletons&F[1])})
 summaries=[]
 for key in sorted({(r['comparison'],r.get('selector')) for r in pairs},key=str):
  rs=[r for r in pairs if (r['comparison'],r.get('selector'))==key]
  summaries.append({'comparison':key[0],'selector':key[1],'issues':len(rs),'mean_lower_pp':statistics.mean(r['lower_pp'] for r in rs),'mean_upper_pp':statistics.mean(r['upper_pp'] for r in rs),'positive_beyond_missing_bounds':sum(r['lower_pp']>0 for r in rs),'negative_beyond_missing_bounds':sum(r['upper_pp']<0 for r in rs),'folds':rs})
 replay=json.loads((BASE/'facilitator-replay-v3/recovery-summary.json').read_text())
 report={'date':'2026-11-19','coverage':coverage,'comparisons':summaries,'ledger':ledger,'singleton_survival':singleton,
  'unresolved_decisions':dict(missing),'set_level_consistency_audit':set_audit,'expected_primary_frames':135,'primary_frames_complete_strict':sum(r['unresolved']==0 for r in coverage if r['kind']=='primary'),
  'facilitator_transport_messages_recovered':len(replay['cells']),'measurement_budget':json.loads((DEST/'budget.json').read_text())['charged_or_reserved'],
  'interpretation':['One-family provisional automated position matching, not human-validated accuracy.','Five development questions; models and agents are dependent; no confirmatory significance or untouched-topic claim.','Intervals assign missing/unclear labels, not semantic truth or sampling uncertainty.','All fixed comparisons retained; original failed-facilitation branch remains separate.','Final token-cap events and extra facilitator expenditure constrain mechanism attribution.','Individual update incidence was not measured; no causal adoption or per-agent echo claim.']}
 (DEST/'aggregate-report.json').write_text(json.dumps(report,indent=2));print(json.dumps({'complete_primary_frames':report['primary_frames_complete_strict'],'expected':135,'unresolved':dict(missing)}))
if __name__=='__main__':main()
