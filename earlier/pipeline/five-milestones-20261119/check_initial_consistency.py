"""Snapshot the already specified union-consistency audit; no live generation reads."""
import importlib.util,json,os,pathlib
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');ROOT=BASE/'five-milestone-measurement-v3';assert os.environ.get('SLURM_JOB_ID')
snapshot=ROOT/'initial-consistency-snapshot';snapshot.mkdir(exist_ok=False)
for name in ['plan.remote.json','decisions','budget.json']:(snapshot/name).symlink_to(ROOT/name)
spec=importlib.util.spec_from_file_location('fixed_analysis_snapshot',BASE/'five-milestones-code/analyze_identity.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.DEST=snapshot;module.main()
r=json.loads((snapshot/'aggregate-report.json').read_text());result={'snapshot_only':True,'set_audit':r['set_level_consistency_audit'],'primary_scores_not_replaced':True,'new_API_calls':0,'individual_decisions_unresolved':r['unresolved_decisions']['individual_initial']}
(ROOT/'initial-consistency-summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
