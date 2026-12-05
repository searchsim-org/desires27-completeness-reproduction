"""Remote calibration-only feasibility audit; embedding proxy is not completeness."""
import collections,hashlib,json,math,os,pathlib,random,statistics
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__')
BASE=ROOT/'full-rq-execution-20261105-v1'
OUT=ROOT/'interview-design-20261118'
def cosine(a,b):
 return sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
def diversity(ids,v):return statistics.mean(1-cosine(v[a],v[b]) for i,a in enumerate(ids) for b in ids[:i])
def main():
 assert os.environ.get('SLURM_JOB_ID')
 OUT.mkdir(exist_ok=True)
 path=BASE/'embeddings/calibration-vectors-v1/calibration-spec-vectors.json';o=json.loads(path.read_text())
 ids=sorted(o['specification_ids']);vectors=o['vectors'];issues=o['calibration_issue_order']
 assert len(ids)==32 and len(issues)==5 and all(len(vectors[i])==3840 for i in ids)
 families={f:[s for s in ids if s.startswith(f+':')] for f in ['mistral','qwen']}
 assert all(len(v)==16 for v in families.values())
 folds=[];rosters=[];rng=random.Random(20261118)
 for fold in range(5):
  test={s:vectors[s][fold*768:(fold+1)*768] for s in ids}
  train={s:vectors[s][:fold*768]+vectors[s][(fold+1)*768:] for s in ids}
  centroid=[statistics.mean(train[s][j] for s in ids) for j in range(3072)]
  chosen=[];counts=collections.Counter()
  while len(chosen)<10:
   eligible=[s for s in ids if s not in chosen and counts[s.split(':')[0]]<5]
   def score(s):return min(1-cosine(train[s],train[t]) for t in chosen) if chosen else 1-cosine(train[s],centroid)
   selected=min(eligible,key=lambda s:(-score(s),s));chosen.append(selected);counts[selected.split(':')[0]]+=1
  rosters.append(set(chosen));baselines={k:[] for k in ['mixed','mistral','qwen']}
  for _ in range(200):
   mixed=rng.sample(families['mistral'],5)+rng.sample(families['qwen'],5)
   baselines['mixed'].append(diversity(mixed,test))
   for fam in families:baselines[fam].append(diversity(rng.sample(families[fam],10),test))
  folds.append({'development_fold_index':fold,'selected_heldout_embedding_diversity':diversity(chosen,test),
   'random_mean_embedding_diversity':{k:statistics.mean(v) for k,v in baselines.items()},
   'selected_families':dict(counts)})
 overlaps=[len(a&b)/len(a|b) for i,a in enumerate(rosters) for b in rosters[:i]]
 queue=BASE/'native-calibration-position-v5-compact-v2'
 labels={j:len(list((queue/('decisions-'+j)).glob('*.json'))) for j in ['a','b']}
 prepared={j:len(list((queue/'prepared'/('public-'+j)).glob('*.json'))) for j in ['a','b']}
 report={'bank_responses':480,'specifications':32,'development_issues':5,'seeds':3,'family_counts':{k:len(v) for k,v in families.items()},
  'profile_type':'existing synthetic age/living-environment profiles plus no-profile controls; no new interviews',
  'vector_file_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'annotation_completed_packet_counts':labels,'prepared_packet_counts':prepared,
  'folds':folds,'mean_roster_jaccard':statistics.mean(overlaps),'paid_calls':0,'untouched_outcomes_read':False,
  'interpretation':'Calibration-only embedding proxy; model writing style can cause distance. Neither semantic completeness nor a selected confirmatory society.'}
 (OUT/'bank-feasibility.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=='__main__':main()
