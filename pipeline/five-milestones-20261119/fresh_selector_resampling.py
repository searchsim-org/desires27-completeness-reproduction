"""Secondary membership check against 200 random draws with common incidence labels."""
import collections,hashlib,json,os,pathlib,random,statistics
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'five-milestone-measurement-v3'
def main():
 assert os.environ.get('SLURM_JOB_ID');plan=json.loads((ROOT/'plan.remote.json').read_text());generation=json.loads((BASE/'facilitator-replay-v3/plan.json').read_text());frames={f['frame_id']:f for f in plan['frames'] if f['metadata']['kind']=='individual_initial'};rs=collections.defaultdict(dict)
 for t in plan['tasks']:
  if t['frame_id'] not in frames:continue
  p=ROOT/'decisions'/(t['task_id']+'.json')
  if p.exists():
   for r in json.loads(p.read_text())['decisions']:rs[t['frame_id']][r['id']]=r
 banks={}
 for fid,f in frames.items():
  m=f['metadata'];refs={r['id'] for r in plan['references'][m['issue']]['references']};known={rid for rid,r in rs[fid].items() if r['full']};unknown=(refs-set(rs[fid]))|{rid for rid,r in rs[fid].items() if r['unresolved']};banks[m['fold'],m['candidate']]=(known,known|unknown)
 candidates=sorted({f['metadata']['candidate'] for f in frames.values()});families={fam:[c for c in candidates if c.startswith(fam+':')] for fam in ['mistral','qwen']};rows=[];contrasts=[]
 for fold,issue in enumerate(sorted(plan['references'])):
  n=len(plan['references'][issue]['references']);rng=random.Random(20261118+fold)
  def value(roster):return tuple(len(set().union(*(banks[fold,c][i] for c in roster)))/n for i in [0,1])
  draws=[value(rng.sample(families['mistral'],5)+rng.sample(families['qwen'],5)) for _ in range(200)];random_mean=tuple(statistics.mean(v[i] for v in draws) for i in [0,1])
  selected={c['selector']:value(c['candidate_ids']) for c in generation['cells'] if c['fold']==fold}
  for selector,v in selected.items():rows.append({'fold':fold,'selector':selector,'lower_recall':v[0],'upper_recall':v[1]})
  rows.append({'fold':fold,'selector':'random_mean_200','lower_recall':random_mean[0],'upper_recall':random_mean[1]})
  for other,v in [('random_mean_200',random_mean),('top_individual',selected['top_individual'])]:contrasts.append({'fold':fold,'comparator':other,'lower_pp':100*(selected['complementary'][0]-v[1]),'upper_pp':100*(selected['complementary'][1]-v[0])})
 summary=[]
 for other in ['random_mean_200','top_individual']:
  vals=[r for r in contrasts if r['comparator']==other];summary.append({'comparator':other,'mean_lower_pp':statistics.mean(r['lower_pp'] for r in vals),'mean_upper_pp':statistics.mean(r['upper_pp'] for r in vals)})
 (ROOT/'fresh-selector-resampling.json').write_text(json.dumps({'rows':rows,'contrasts':contrasts,'summary':summary,'draws_per_question':200,'new_API_calls':0,'interpretation':'Secondary check using common individual-output labels and frozen rosters. All five questions retained. Random draws are dependent resamples of one bank, not 200 independent issues; primary set-level scores unchanged.'},indent=2));print(json.dumps(summary))
if __name__=='__main__':main()
