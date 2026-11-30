"""Development replication preparation and gated confirmation activation; remote only."""
import argparse,collections,hashlib,importlib.util,json,os,pathlib,random,shutil
from confirm_design import digest,expected_ids,check_release,generation_source_dir,confirmation_header
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
DEV=BASE/'development-replications-v1';STAGED=BASE/'confirmation-staging-v1';CONFIRM=BASE/'confirmation-v1'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,value):path.write_text(json.dumps(value,indent=2))
def code_hashes():return {name:sha(pathlib.Path(__file__).with_name(name)) for name in ['confirm_design.py','confirm_prepare.py','confirm_runner.py','confirm_slurm.sh','confirm_legacy_selector.py']}


def development():
    """Reads only the existing five-question, question-only development file."""
    assert not DEV.exists()
    parent=generation_source_dir(BASE);plan=json.loads((parent/'plan.json').read_text())
    assert len(plan['allowed_issues'])==5 and plan['repetitions']==1
    questions=json.loads((parent/'questions-only.json').read_text());assert {q['issue_sha256'] for q in questions}==set(plan['allowed_issues'])
    templates=json.loads((parent/'prompt-templates.json').read_text())['templates'];assert templates['private_update']==templates['ordinary_update']
    assert plan['output_caps']=={'initial':256,'facilitator':512,'update':256,'final':768}
    DEV.mkdir();(DEV/'outputs').mkdir()
    for name in ['persona-manifest.json','prompt-templates.json','questions-only.json']:shutil.copyfile(parent/name,DEV/name)
    manifest=json.loads((DEV/'persona-manifest.json').read_text())
    frozen={'version':'development-replications-v1','development_only':True,'allowed_issues':sorted(plan['allowed_issues']),'cells':plan['cells'],
        'repetitions':[1,2],'conditions':['private','ordinary','direct'],'rounds':1,'temperature':plan['temperature'],'top_p':plan['top_p'],
        'max_input_tokens':plan['max_input_tokens'],'output_caps':{'initial':256,'update':256,'final':768},'finalizer_family':'qwen',
        'parent_plan_sha256':sha(parent/'plan.json'),'source_material_sha256':{name:sha(DEV/name) for name in ['persona-manifest.json','prompt-templates.json','questions-only.json']},
        'code_sha256':code_hashes(),'paid_generation_API_calls':0,'references_used_for_generation':False,'reserved_questions_opened':False,
        'interpretation':'Two fresh repeated generations of exact frozen development rosters; seed0original remains separate. No new selector, dataset, interaction condition, or annotation.'}
    ids=expected_ids(frozen,manifest);assert sum(map(len,ids.values()))<=1010
    save(DEV/'plan.json',frozen);summary={'status':'frozen development-only replication','questions':5,'repetitions':[1,2],'physical_requests':{':'.join(k):len(v) for k,v in ids.items()},'total_physical_requests':sum(map(len,ids.values())),
        'requested_max_gpu_hours':10,'paid_generation_API_calls':0,'paid_annotation_calls':0,'reserved_questions_opened':False,'plan_sha256':sha(DEV/'plan.json')}
    save(DEV/'preparation-summary.json',summary);print(json.dumps(summary))


def roster_staging():
    """All-five-development selector, no reserved question or reference file opened."""
    STAGED.mkdir(exist_ok=True);root=BASE/'interview-measurement-v1/recovered-v1'
    plan=json.loads((root/'plan.json').read_text());packets=json.loads((root/'packets.remote.json').read_text())
    candidates=sorted({p['private']['candidate_id'] for p in packets});issues=sorted({p['private']['issue'] for p in packets});assert len(candidates)==32 and len(issues)==5
    coverage={c:{} for c in candidates};denominators={};unresolved=0
    for p in packets:
        c,q=p['private']['candidate_id'],p['private']['issue'];refs={r['id'] for r in p['public']['references']};denominators[q]=len(refs)
        measured=json.loads((root/'deepseek-flash'/(p['packet_id']+'.json')).read_text());rows={r['id']:r for r in measured.get('decisions',[])}
        coverage[c][q]={rid for rid,row in rows.items() if row['full']};unresolved+=len(refs-set(rows))+sum(r['unresolved'] for r in rows.values())
    # Byte-for-byte archive of the existing rank_recovered.py, never a new selector.
    spec=importlib.util.spec_from_file_location('legacy_selector',pathlib.Path(__file__).with_name('confirm_legacy_selector.py'))
    selector=importlib.util.module_from_spec(spec);spec.loader.exec_module(selector)
    rosters={mode:sorted(selector.select(candidates,coverage,issues,denominators,mode)) for mode in ['top_individual','complementary']}
    staged={'status':'staged, not confirmatory release','training_issues':issues,'rosters':rosters,'candidate_ids':candidates,
        'selection_metric':'Legacy recovered DeepSeek known-full interview labels, not the new graded endpoint instrument','unresolved_interview_labels':unresolved,
        'random_rule':'Per reserved issue rank i, Random(20261118+i) draws five Mistral and five Qwen; fixed across repeats/conditions.',
        'selection_source_hashes':{'plan':sha(root/'plan.json'),'packets':sha(root/'packets.remote.json'),'selector':sha(pathlib.Path(spec.origin))},'reserved_questions_opened':False}
    save(STAGED/'rosters.json',staged);print(json.dumps({'staged_rosters':2,'training_questions':5,'legacy_metric_mismatch_disclosed':True,'reserved_questions_opened':False}))


def activate(release_path,contract_path,question_only_path,measurement_rule_path):
    """This is the ONLY function allowed to read the reserved question material."""
    roster_path=STAGED/'rosters.json';release=json.loads(release_path.read_text())
    check_release(release,sha(contract_path),sha(roster_path),sha(measurement_rule_path))
    contract=json.loads(contract_path.read_text());staged=json.loads(roster_path.read_text())
    assert contract['status']=='frozen' and contract['questions']==55 and contract['seeds']==3
    assert not CONFIRM.exists();development=set(staged['training_issues'])
    # Only after all gates pass do we open the source that contains reserved text.
    questions=[json.loads(line) for line in question_only_path.read_text().splitlines()];reserved=[q for q in questions if q['issue_sha256'] not in development];assert len(reserved)==55
    reserved=sorted(reserved,key=lambda q:q['issue_sha256']);cells=[]
    for fold,q in enumerate(reserved):
        issue=q['issue_sha256'];assert hashlib.sha256(q['question'].encode()).hexdigest()==issue
        rng=random.Random(20261118+fold);random_roster=rng.sample([c for c in staged['candidate_ids'] if c.startswith('mistral:')],5)+rng.sample([c for c in staged['candidate_ids'] if c.startswith('qwen:')],5)
        for sel,candidates in dict(staged['rosters'],random=sorted(random_roster)).items():cells.append({'fold':fold,'issue':issue,'selector':sel,'candidate_ids':candidates})
    CONFIRM.mkdir();(CONFIRM/'outputs').mkdir()
    source=generation_source_dir(BASE)
    for name in ['persona-manifest.json','prompt-templates.json']:
        assert sha(source/name)==json.loads((source/'plan.json').read_text())['source_material_sha256'][name]
        if DEV.exists():assert sha(source/name)==sha(DEV/name),'Development and confirmation prompt/profile snapshots differ'
        shutil.copyfile(source/name,CONFIRM/name)
    save(CONFIRM/'questions-only.json',reserved);shutil.copyfile(release_path,CONFIRM/'scientific-release.json');shutil.copyfile(contract_path,CONFIRM/'analysis-contract.json')
    plan={**confirmation_header(),'allowed_issues':[q['issue_sha256'] for q in reserved],'cells':cells,
        'scientific_release_sha256':sha(CONFIRM/'scientific-release.json'),'analysis_contract_sha256':sha(CONFIRM/'analysis-contract.json'),
        'source_material_sha256':{name:sha(CONFIRM/name) for name in ['persona-manifest.json','prompt-templates.json','questions-only.json']},'code_sha256':code_hashes(),
        'references_used_for_generation':False,'paid_generation_API_calls':0,'annotation_budget_gate_separate':True}
    save(CONFIRM/'plan.json',plan);print(json.dumps({'activated_questions':55,'repetitions':3,'plan_sha256':sha(CONFIRM/'plan.json')}))


if __name__=='__main__':
    assert os.environ.get('SLURM_JOB_ID'),'Remote Slurm preparation only'
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['development','rosters','activate']);parser.add_argument('--release',type=pathlib.Path);parser.add_argument('--contract',type=pathlib.Path);parser.add_argument('--question-only',type=pathlib.Path);parser.add_argument('--measurement-rule',type=pathlib.Path);a=parser.parse_args()
    if a.mode=='development':development()
    elif a.mode=='rosters':roster_staging()
    else:activate(a.release,a.contract,a.question_only,a.measurement_rule)
