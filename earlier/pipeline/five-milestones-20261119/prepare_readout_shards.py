"""Partition independent final requests without changing any prompt, seed, or count."""
import hashlib,json,os,pathlib
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'facilitator-replay-v3';CODE=BASE/'five-milestones-code'
assert os.environ.get('SLURM_JOB_ID');parent=json.loads((ROOT/'plan.json').read_text());allcells=[]
for selector in ['complementary','top_individual','random']:
 directory=ROOT/'readout-shards'/selector;directory.mkdir(parents=True,exist_ok=False);(directory/'outputs').mkdir()
 for name in ['persona-manifest.json','prompt-templates.json','questions-only.json']:(directory/name).symlink_to(ROOT/name)
 for filename in ['initial-qwen.sqlite','initial-mistral.sqlite','update-qwen.sqlite','update-mistral.sqlite','facilitator-qwen.sqlite']:(directory/'outputs'/filename).symlink_to(ROOT/'outputs'/filename)
 plan=dict(parent);plan['cells']=[c for c in parent['cells'] if c['selector']==selector];assert len(plan['cells'])==5;allcells+=plan['cells'];(directory/'plan.json').write_text(json.dumps(plan,indent=2))
 freeze={'selector':selector,'parent_plan_sha256':hashlib.sha256((ROOT/'plan.json').read_bytes()).hexdigest(),'shard_plan_sha256':hashlib.sha256((directory/'plan.json').read_bytes()).hexdigest(),'runner_sha256':hashlib.sha256((CODE/'run_readout_shard.py').read_bytes()).hexdigest(),'expected_calls':25,'prompt_or_seed_changes':False}
 (directory/'shard-freeze.json').write_text(json.dumps(freeze,indent=2))
assert sorted(json.dumps(c,sort_keys=True) for c in allcells)==sorted(json.dumps(c,sort_keys=True) for c in parent['cells'])
print(json.dumps({'shards':3,'cells':15,'unchanged_final_requests':75}))
