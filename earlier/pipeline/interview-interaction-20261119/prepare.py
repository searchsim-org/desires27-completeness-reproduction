"""Freeze developmental rosters and a reference-free interaction generation plan."""
from study_prompts import prompt as _prompt
import hashlib,json,os,pathlib,random,shutil
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__')
BASE=ROOT/'interview-design-20261118';OUT=BASE/'interaction-development-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 assert os.environ.get('SLURM_JOB_ID')
 ranking=BASE/'interview-measurement-v1/recovered-v1/ranking-aggregate.json'
 r=json.loads(ranking.read_text());old=ROOT/'full-rq-execution-20261105-v1/prepared'
 allowed=sorted(json.loads((old/'rq5-calibration-plan.json').read_text())['calibration_issues']);assert len(allowed)==5
 manifest=json.loads((BASE/'persona-manifest.json').read_text());candidates=sorted(c['candidate_id'] for c in manifest['candidates'])
 cells=[]
 for fold,issue in enumerate(allowed):
  rosters={}
  for selector in ['complementary','top_individual']:
   rs=[row for row in r['rosters'] if row['fold']==fold and row['channel']=='deepseek-flash' and row['scenario']=='known_full' and row['selector']==selector]
   assert len(rs)==1;rosters[selector]=rs[0]['candidate_ids']
  rng=random.Random(20261118+fold)
  rosters['random']=rng.sample([c for c in candidates if c.startswith('mistral:')],5)+rng.sample([c for c in candidates if c.startswith('qwen:')],5)
  for selector,roster in rosters.items():
   assert len(roster)==len(set(roster))==10
   assert sum(c.startswith('qwen:') for c in roster)==5
   cells.append({'fold':fold,'issue':issue,'selector':selector,'candidate_ids':sorted(roster),
     'selection_training_issues':[q for q in allowed if q!=issue]})
 questions=[]
 for line in (old/'questions-only.jsonl').read_text().splitlines():
  q=json.loads(line)
  if q['issue_sha256'] in allowed:
   assert hashlib.sha256(q['question'].encode()).hexdigest()==q['issue_sha256'];questions.append(q)
 assert len(questions)==5
 OUT.mkdir(exist_ok=False)
 for name in ['persona-manifest.json','prompt-templates.json']:shutil.copyfile(BASE/name,OUT/name)
 (OUT/'questions-only.json').write_text(json.dumps(questions,indent=2))
 plan={'version':'interview-interaction-development-v1','date':'2026-11-19','cells':cells,'allowed_issues':allowed,
  'selection_source_sha256':sha(ranking),'selection_basis':'DeepSeek known-full developmental rosters, fixed across all subsequent conditions. Chosen because this is the most complete available label set; not a new validated primary measurement rule.',
  'random_rule':'First seeded balanced draw from the fixed development ranking random generator; no selection by test score.',
  'status':'Exploratory development continuation; no confirmatory roster and no untouched outcomes.',
  'repetitions':1,'rounds':1,'temperature':.7,'top_p':.9,'max_input_tokens':8192,
  'output_caps':{'initial':256,'facilitator':512,'update':256,'final':768},
  'conditions':['private','ordinary','facilitated'],'facilitator_family':'qwen','finalizer_family':'qwen',
  'roster_sensitivity':'Other annotation scenarios remain recorded; fresh candidate answers are generated for the entire pool so alternative initial-roster coverage can be evaluated without new generation.',
  'facilitator_failure_policy':'No semantic or format retry. Preserve raw message. If JSON/schema/quote provenance fails, supply an empty clarification list, flag noncompliance, retain this case in intention-to-treat comparison. Semantic premise checks remain separate.',
  'facilitator_content_policy':'Only valid request objects reach agents; no external context or reference text. Exact quote validation does not certify semantic faithfulness.',
  'fairness':'Identical update instruction, same cached initial answers, same output allowance and same finalizer; facilitator and peer-input expenditure recorded, not assumed cost-matched.',
  'paired_sampling':_prompt('interview-interaction-20261119', 'prepare.45.20'),
  'max_physical_calls':700,'max_output_tokens':221440,
  'measurement':'No paid API measurement in this stage. Future labels must preserve current budgets and documented validity limits.',
  'source_material_sha256':{n:sha(OUT/n) for n in ['persona-manifest.json','prompt-templates.json','questions-only.json']},
  'code_sha256':{n:sha(BASE/'interaction-code'/n) for n in ['prepare.py','run.py','run.slurm','integrity.py','facilitator_contract.py']}}
 (OUT/'plan.json').write_text(json.dumps(plan,indent=2))
 print(json.dumps({'cells':len(cells),'fresh_initial_calls':160,'max_new_calls':700,'paid_API_calls':0,'rosters_frozen':True}))
if __name__=='__main__':main()
