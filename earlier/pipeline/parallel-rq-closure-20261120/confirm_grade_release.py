"""Record root-authorized dev-only diagnostic grading, not a55question scientific release."""
import hashlib,json,pathlib
from confirm_design import digest
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');CODE=BASE/'graded-matching-code-v1';API=BASE.parent/'frontier-followup-20261117'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    direct=BASE/'parallel-rq-closure-v1/direct-synthesis-v1';d=json.loads((direct/'freeze.json').read_text());key=digest(['graded-matching-v1',d['plan_sha256']]);ledger=json.loads((API/'pilot-budget.json').read_text());assert ledger['calls'][key]['status']=='completed'
    assert ledger['providers']['deepseek']['cap']==11 and ledger['providers']['anthropic']['cap']==51
    paths={'grader_run':CODE/'run.py','rubric':CODE/'rubric.py','negative_normalizer':CODE/'normalize_absent.py','maps':BASE/'graded-matching-v1/literal-completion-v1/positive-class-audit-v1/maps.remote.json','reference_plan':BASE/'graded-matching-v1/plan.remote.json'}
    files={k:{'path':str(p),'sha256':sha(p)} for k,p in paths.items()}
    release={'scope':'two-new-development-seeds-top-final-endpoints','measurement_ready':True,'funding_ready':True,'permitted_cumulative_deepseek_cap':11,'stage_ceiling_usd':.631,
        'measurement_status':'Exact existing graded diagnostic instrument. No human accuracy certification or55question release asserted.',
        'authorization_source':'Root instruction2026-11-20: autochain aftercompleteGPUstage; target3Topendpoints/cost-onlyfallback2; existingD11/A51capsretained, noAnthcalls.',
        'direct_reservation_key':key,'rule_files':files,'measurement_rule_sha256':digest(files),'no_reserved_question_access':True}
    path=BASE/'development-replications-v1/dev-measurement-release.json';assert not path.exists();path.write_text(json.dumps(release,indent=2));print(json.dumps({'scope':release['scope'],'measurement_rule_sha256':release['measurement_rule_sha256'],'stage_ceiling_usd':.631,'current_deepseek_balance':11-ledger['providers']['deepseek']['charged_or_reserved'],'direct_reservation_closed':True}))
if __name__=='__main__':main()
