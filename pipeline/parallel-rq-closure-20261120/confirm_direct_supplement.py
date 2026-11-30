"""Cost-only completion of the already frozen direct endpoint, same .631 total.

Append-only remote root. Base OP/preflight labels and shared task identities stay
immutable. No new comparison, query definition, source, rubric, or provider cap.
"""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,sqlite3,statistics,subprocess,sys
from confirm_budgeted import DeepStage,API,digest,save
from confirm_grade_results import options,linear
from confirm_compatibility import pure_normalizer,safe_import,summarize
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');DEV=BASE/'development-replications-v1';OLD=BASE/'development-replication-measurement-v1';OUT=BASE/'development-replication-direct-supplement-v1';POLICY=DEV/'direct-completion-cost-policy.json'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def supplemental_cap(base_spend,global_charged,global_cap=11.):return max(0.,min(.631-base_spend,global_cap-global_charged-.005))
def eligibility(links,issued,preflight):
    direct={r['task_id'] for r in links if r['condition']=='direct'};op={r['task_id'] for r in links if r['condition'] in ['ordinary','private']};shared_unissued=(direct&op)-set(issued)
    eligible=direct-set(issued)-shared_unissued-set(preflight)
    return sorted(eligible,key=lambda tid:digest(['direct-completion-cost-policy-v1',tid])),{'direct_ids':direct,'op_ids':op,'shared_unissued':shared_unissued,'retained_direct':direct-set(eligible)}
def comparisons(plan,values):
    links=plan['links'];assert len(links)==1674 and {r['condition'] for r in links}=={'ordinary','private','direct'}
    bank={tid:options(v['grade']) for tid,v in values.items()};by={(r['issue'],r['repetition'],r['condition'],r['reference_id']):r['task_id'] for r in links};frames={q:sorted({r['reference_id'] for r in links if r['issue']==q}) for q in plan['issues']};assert len(frames)==5 and sum(map(len,frames.values()))==279
    rows=[];coverage=[]
    for metric in ['full','substantive']:
        for q,refs in frames.items():
            for repetition in [1,2]:
                for condition in ['private','ordinary','direct']:
                    vv=[linear(bank,[(by[q,repetition,condition,rid],1)],metric) for rid in refs];coverage.append({'question_id':q,'repetition':repetition,'condition':condition,'metric':metric,'reference_count':len(refs),'lower':statistics.mean(v[0] for v in vv),'upper':statistics.mean(v[1] for v in vv)})
                for comparator in ['private','direct']:
                    vv=[linear(bank,[(by[q,repetition,'ordinary',rid],1),(by[q,repetition,comparator,rid],-1)],metric) for rid in refs];rows.append({'question_id':q,'seed':repetition,'contrast':'ordinary_minus_'+comparator,'metric':metric,'reference_count':len(refs),'lower':statistics.mean(v[0] for v in vv),'upper':statistics.mean(v[1] for v in vv)})
    return rows,coverage,summarize(rows,[1,2])
def closed_base():
    job=load(DEV/'submission.json')['jobs']['confirm-grade-execute'];rows=subprocess.run(['sacct','-j',job,'--format=JobIDRaw,State','--parsable2','--noheader'],check=True,capture_output=True,text=True).stdout
    assert any(line.split('|')[:2]==[job,'COMPLETED'] for line in rows.splitlines()),'Never read a live base grading writer';return job
def request_metadata(root):
    db=sqlite3.connect('file:'+str(root/'requests.sqlite')+'?mode=ro',uri=True);assert db.execute('pragma integrity_check').fetchone()[0]=='ok';rows=list(db.execute('select id,state,amount from requests'));db.close();assert not any(r[1]=='reserved' for r in rows),'Writer closed with unresolved in-flight reservations';return {r[0]:{'state':r[1],'amount':r[2]} for r in rows}
def main():
    assert sys.platform!='darwin' and os.environ.get('SLURM_JOB_ID');job=closed_base();policy=load(POLICY)
    assert policy['outcome_blind'] is True and policy['new_grade_outcomes_seen_by_root'] is False and policy['maximum_combined_development_grading_usd']==.631 and policy['same_cumulative_caps']=={'deepseek':11,'anthropic':51}
    assert policy['criterion_changed'] is policy['generation_changed'] is policy['reserved_questions_opened'] is False
    assert not OUT.exists(),'Never blindly retry a supplementary paid stage'
    f=load(OLD/'freeze.json');p=load(OLD/'plan.remote.json');allocation=load(OLD/'allocation.json');assert digest(p)==f['plan_sha256'] and allocation['conditions']==['private','ordinary']
    release=load(pathlib.Path(f['measurement_release_path']));assert sha(pathlib.Path(f['measurement_release_path']))==f['measurement_release_sha256'] and release['measurement_rule_sha256']==f['measurement_rule_sha256']
    for row in release['rule_files'].values():assert sha(pathlib.Path(row['path']))==row['sha256']
    for name,value in f['code_sha256'].items():assert sha(pathlib.Path(__file__).with_name(name))==value
    assert sha(DEV/'plan.json')==f['generation_plan_sha256'] and sha(DEV/'outputs/final-qwen.sqlite')==f['generation_database_sha256']
    requests=request_metadata(OLD);base_spend=sum(r['amount'] for r in requests.values());assert base_spend<=.631+1e-12
    ledger=load(API/'pilot-budget.json');assert ledger['providers']['deepseek']['cap']==11 and ledger['providers']['anthropic']['cap']==51
    key=digest(['two-seed-development-top-grade-v1',f['plan_sha256']]);assert ledger['calls'][key]['status']=='completed' and abs(ledger['calls'][key]['cost_upper_usd']-base_spend)<1e-9
    cap=supplemental_cap(base_spend,ledger['providers']['deepseek']['charged_or_reserved']);preflight={r['task_id'] for r in p['links'] if r['condition']=='direct' and r['reference_id']==f['preflight_reference_order'][r['issue']]};order,identity=eligibility(p['links'],requests,preflight);taskmap={t['id']:t for t in p['tasks']};assert set(order)<=set(taskmap) and not set(order)&set(requests) and not set(order)&identity['op_ids'] and len([r for r in p['links'] if r['condition']=='direct'])==558
    source_paths=[POLICY,OLD/'freeze.json',OLD/'plan.remote.json',OLD/'allocation.json',OLD/'summary.json',OLD/'decisions.remote.json',OLD/'requests.sqlite',pathlib.Path(f['measurement_release_path'])];base_hashes={str(path):sha(path) for path in source_paths}
    # Funding and order are frozen using ONLY request identities/states and costs.
    OUT.mkdir();(OUT/'raw.remote').mkdir();payload={'tasks':[taskmap[tid] for tid in order],'original_plan_sha256':f['plan_sha256'],'policy_sha256':sha(POLICY),'eligible_order':order};save(OUT/'plan.remote.json',payload)
    freeze={'scope':'same frozen new-run Top direct comparator; no new queries','base_writer_job':job,'base_actual_upper_usd':base_spend,'supplemental_stage_cap':cap,'maximum_base_plus_supplement':.631,'global_charged_or_reserved_before':ledger['providers']['deepseek']['charged_or_reserved'],'global_margin':.005,'policy_sha256':sha(POLICY),'base_artifact_sha256':base_hashes,'measurement_rule_sha256':f['measurement_rule_sha256'],'rule_files':release['rule_files'],'original_logical_pairs':1674,'original_direct_logical_pairs':558,'eligible_never_issued_direct_tasks':len(order),'retained_direct_task_count':len(identity['retained_direct']),'excluded_shared_op_direct_never_issued':len(identity['shared_unissued']),'direct_preflight_task_count':len(preflight),'fixed_hash_order_sha256':digest(order),'plan_sha256':digest(payload),'funding_selected_before_loading_any_grade_values':True,'no_op_grade_changes':True,'no_existing_request_reissues':True,'provider_caps':{'deepseek':11,'anthropic':51},'anthropic_calls':0,'code_sha256':{q.name:sha(q) for q in [pathlib.Path(__file__),pathlib.Path(__file__).with_name('confirm_budgeted.py'),pathlib.Path(__file__).with_name('confirm_grade_results.py'),pathlib.Path(__file__).with_name('confirm_compatibility.py')]}}
    save(OUT/'freeze.json',freeze);print(json.dumps({'supplement_prepared':True,'base_actual_upper_usd':base_spend,'stage_cap':cap,'eligible_never_issued_direct_tasks':len(order),'retained_direct_task_count':len(identity['retained_direct']),'excluded_shared_unissued':len(identity['shared_unissued']),'policy_sha256':freeze['policy_sha256'],'funding_uses_only_costs_and_identities':True}),flush=True)
    raw={};stage=None
    if cap>0 and order:
        stage=DeepStage(OUT,cap,freeze['plan_sha256'],'two-seed-development-direct-completion-v1')
        try:raw=stage.batch([taskmap[tid] for tid in order])
        finally:stage.close()
    supplement_spend=stage.spent if stage is not None else 0.;assert base_spend+supplement_spend<=.631+1e-9
    # Only after supplementary calls/ledger close do we inspect scores or emit effects.
    base_values=load(OLD/'decisions.remote.json');assert abs(base_spend-load(OLD/'summary.json')['charged_or_reserved'])<1e-9;assert not set(order)&set(base_values),'Existing logical decision must not be overwritten';combined=dict(base_values);supplement_values={};aliases=0
    rubric=safe_import(pathlib.Path(release['rule_files']['rubric']['path']),'supplement_rubric');normalizer=pure_normalizer(pathlib.Path(release['rule_files']['negative_normalizer']['path']),pathlib.Path(release['rule_files']['grader_run']['path']),rubric)
    for tid in order:
        task=taskmap[tid];r=raw.get(tid,{'state':'budget_unresolved'});okay=r.get('state')=='completed' and r.get('stop') not in ['length','max_tokens'];v=rubric.grade_result(r.get('text',''),task['source'],task['requirements']) if okay else {'valid':False,'grade':'U'}
        if not v['valid']:
            candidate=normalizer.normalize(r,task['source'],task['requirements'])
            if candidate is not None:v=candidate;aliases+=1
        supplement_values[tid]=v;combined[tid]=v
    for tid in identity['direct_ids']:
        if tid not in combined:combined[tid]={'valid':False,'grade':'U','never_issued':True}
    assert all(combined[tid]==base_values[tid] for tid in identity['op_ids']) and all(combined[tid]==base_values[tid] for tid in preflight),'Never alter OP or direct-preflight decisions'
    for path,value in base_hashes.items():assert sha(pathlib.Path(path))==value,'An immutable base artifact changed'
    if stage is not None:issued=request_metadata(OUT);closed_ledger=load(API/'pilot-budget.json');assert closed_ledger['calls'][stage.key]['status']=='completed'
    else:issued={};closed_ledger=load(API/'pilot-budget.json')
    assert not set(issued)&set(requests) and set(issued)<=set(order) and closed_ledger['providers']['deepseek']['charged_or_reserved']<=11+1e-9 and closed_ledger['providers']['anthropic']['charged_or_reserved']<=51+1e-9
    save(OUT/'supplement-decisions.remote.json',supplement_values);save(OUT/'combined-decisions.remote.json',combined);rows,coverage,comparison=comparisons(p,combined)
    inventory={'base_actual_upper_usd':base_spend,'supplement_actual_or_reserved_upper_usd':supplement_spend,'combined_development_grading_upper_usd':base_spend+supplement_spend,'combined_cap':.631,'supplement_stage_cap':cap,'actual_supplement_issued':len(issued),'supplement_issued_states':dict(collections.Counter(r['state'] for r in issued.values())),'eligible_never_issued_direct_tasks':len(order),'supplement_not_issued':len(set(order)-set(issued)),'retained_direct_preflight_task_count':len(preflight),'retained_direct_physically_issued_base_tasks':len(identity['direct_ids']&set(requests)),'excluded_shared_op_direct_never_issued':len(identity['shared_unissued']),'direct_unique_tasks':len(identity['direct_ids']),'direct_logical_pairs':558,'total_logical_pairs':1674,'negative_alias_normalizations_supplement':aliases,'base_artifacts_unchanged':True,'all_op_and_preflight_decisions_unchanged':True,'no_existing_request_reissued':True,'anthropic_calls':0,'no_outcome_based_funding':True,'provider_usage_is_conservative_upper_not_invoice':True}
    save(OUT/'request-inventory.json',inventory)
    report={'status':'closed supplementary direct completion under existing cost policy','scope':'Same five development questions and two new runs, strongest-individual roster, original three conditions','comparison_summaries':comparison,'paired_question_seed_records':rows,'coverage':coverage,'request_inventory':inventory,'policy_sha256':sha(POLICY),'freeze_sha256':sha(OUT/'freeze.json'),'measurement_rule_sha256':f['measurement_rule_sha256'],'op_base_record_preserved':True,'direct_preflight_preserved':True,'missing_records_remain_unknown':True,'five_independent_questions_not_ten_or_agents':True,'measurement_gate_released':False,'reserved_questions_opened':False,'manuscript_modified':False,'overleaf_synced':False,'interpretation':_prompt('parallel-rq-closure-20261120', 'confirm_direct_supplement.80.739')}
    save(OUT/'combined-report.json',report);save(OUT/'receipt.json',{'policy_sha256':sha(POLICY),'base_artifact_sha256':base_hashes,'aggregate_sha256':{name:sha(OUT/name) for name in ['freeze.json','request-inventory.json','combined-report.json']},'supplement_closed':True,'no_primary_replacement':True});print(json.dumps({'supplement_closed':True,**inventory,'aggregate_path':str(OUT/'combined-report.json')}),flush=True)

if __name__=='__main__':main()
