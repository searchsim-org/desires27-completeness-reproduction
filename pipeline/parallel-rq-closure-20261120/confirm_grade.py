"""Hash-locked adapter for finished two-seed DEVELOPMENT replications; no reserved data."""
from study_prompts import prompt as _prompt
import argparse,collections,hashlib,importlib.util,json,os,pathlib,sqlite3,sys
from confirm_design import digest,expected_ids
from confirm_budgeted import DeepStage,save,API
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118');DEV=BASE/'development-replications-v1';OUT=BASE/'development-replication-measurement-v1'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def allocate_cost_only(stage,tasks,links,preflight_ids,target,fallback):
    """Only observed cost metadata determines three-versus-two endpoint allocation."""
    raw=stage.batch([tasks[x] for x in preflight_ids]);cost_by_condition={}
    for condition in ['private','ordinary','direct']:
        ids={x['task_id'] for x in links if x['task_id'] in preflight_ids and x['condition']==condition};costs=[raw[x].get('cost') for x in ids if raw[x].get('cost') is not None]
        assert costs,'No observed cost for a fixed preflight stratum';cost_by_condition[condition]=sum(costs)/len(costs)
    def forecast(conditions):
        remaining={x['task_id']:x['condition'] for x in links if x['condition'] in conditions and x['task_id'] not in raw}
        return stage.spent+1.1*sum(cost_by_condition[c] for c in remaining.values())+.002
    forecasts={'three':forecast(target),'two':forecast(fallback)}
    selected=target if forecasts['three']<=stage.cap else fallback if forecasts['two']<=stage.cap else []
    allocation={'conditions':selected,'forecasts':forecasts,'cost_only':True,'stage_cap':stage.cap,'preflight_pairs':len(preflight_ids)}
    selected_ids={x['task_id'] for x in links if x['condition'] in selected};raw.update(stage.batch([tasks[x] for x in sorted(selected_ids-set(raw))]));return raw,selected,allocation


def verify_measurement_release(path):
    r=json.loads(path.read_text());assert r.get('measurement_ready') is True and r.get('funding_ready') is True
    assert r['scope']=='two-new-development-seeds-top-final-endpoints' and r['permitted_cumulative_deepseek_cap']==11
    ledger=json.loads((API/'pilot-budget.json').read_text());assert ledger['providers']['deepseek']['cap']==11
    assert ledger['calls'][r['direct_reservation_key']]['status']=='completed','Direct scoring reservation must close first'
    for name,row in r['rule_files'].items():assert sha(pathlib.Path(row['path']))==row['sha256'],'Measurement source changed: '+name
    assert digest(r['rule_files'])==r['measurement_rule_sha256'];return r


def prepare(release_path):
    assert not OUT.exists();release=verify_measurement_release(release_path);plan=json.loads((DEV/'plan.json').read_text());assert plan['development_only'] and len(plan['allowed_issues'])==5
    manifest=json.loads((DEV/'persona-manifest.json').read_text());expected=expected_ids(plan,manifest)['final','qwen'];dbpath=DEV/'outputs/final-qwen.sqlite'
    db=sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True);events={k:json.loads(v) for k,v in db.execute('select request_key,payload from events')};assert set(events)==expected;assert not list(db.execute("select 1 from attempts where status!='completed'"));db.close();assert len(events)==90
    reference_plan=json.loads(pathlib.Path(release['rule_files']['reference_plan']['path']).read_text());maps=json.loads(pathlib.Path(release['rule_files']['maps']['path']).read_text());refs={r['id']:r for r in reference_plan['references']};assert len(refs)==279 and {r['issue'] for r in refs.values()}==set(plan['allowed_issues'])
    grader_path=pathlib.Path(release['rule_files']['grader_run']['path']);sys.path.insert(1,str(grader_path.parent));spec=importlib.util.spec_from_file_location('frozen_grader',grader_path);g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
    tasks={};links=[]
    for key,event in events.items():
        i=event['identity'];assert not event['references_used'] and i['condition'] in ['private','ordinary','direct']
        if i['selector']!='top_individual':continue
        for mid,r in refs.items():
            if r['issue']!=i['issue']:continue
            mm=maps[mid];assert mm['valid'] and not mm['unresolved'],'No silent change to current279-reference map'
            prompt=g.grade_prompt(r,{'source':event['text']},mm['map']);tid=digest(['dev-repeat-graded-v1',release['measurement_rule_sha256'],prompt])
            tasks.setdefault(tid,{'id':tid,'prompt':prompt,'max_tokens':256,'source':event['text'],'requirements':len(mm['map']['required'])})
            links.append({'task_id':tid,'source_id':key,'issue':i['issue'],'repetition':i['repetition'],'selector':i['selector'],'condition':i['condition'],'reference_id':r['reference_id']})
    assert len(links)==1674
    ledger=json.loads((API/'pilot-budget.json').read_text());stage_cap=min(ledger['providers']['deepseek']['cap']-ledger['providers']['deepseek']['charged_or_reserved']-.005,release['stage_ceiling_usd']);assert stage_cap>0
    OUT.mkdir();(OUT/'raw.remote').mkdir()
    frozen={'development_only':True,'questions':5,'repetitions':[1,2],'logical_pairs':len(links),'physical_unique_requests':len(tasks),'measurement_rule_sha256':release['measurement_rule_sha256'],
        'measurement_release_path':str(release_path),'measurement_release_sha256':sha(release_path),'generation_plan_sha256':sha(DEV/'plan.json'),'generation_database_sha256':sha(dbpath),'stage_cap':stage_cap,
        'target_conditions':['private','ordinary','direct'],'fallback_conditions':['private','ordinary'],
        'cost_allocation':_prompt('parallel-rq-closure-20261120', 'confirm_grade.55.26'),
        'code_sha256':{p.name:sha(p) for p in [pathlib.Path(__file__),pathlib.Path(__file__).with_name('confirm_budgeted.py')]},'paid_api_calls_before_execute':0,'reserved_questions_opened':False}
    # Same first reference per question is used for all conditions and repetitions.
    chosen={q:sorted({x['reference_id'] for x in links if x['issue']==q},key=lambda rid:digest(['replication-cost-preflight-v1',q,rid]))[0] for q in plan['allowed_issues']}
    frozen['preflight_reference_order']=chosen
    payload={'tasks':list(tasks.values()),'links':links,'issues':sorted(plan['allowed_issues'])};frozen['plan_sha256']=digest(payload);save(OUT/'plan.remote.json',payload);save(OUT/'freeze.json',frozen);print(json.dumps(frozen))


def execute():
    f=json.loads((OUT/'freeze.json').read_text());release_path=pathlib.Path(f['measurement_release_path']);assert sha(release_path)==f['measurement_release_sha256'];release=verify_measurement_release(release_path)
    for name,expected in f['code_sha256'].items():assert sha(pathlib.Path(__file__).with_name(name))==expected
    assert sha(DEV/'plan.json')==f['generation_plan_sha256'] and sha(DEV/'outputs/final-qwen.sqlite')==f['generation_database_sha256']
    p=json.loads((OUT/'plan.remote.json').read_text());assert digest(p)==f['plan_sha256']
    sys.path.insert(1,str(pathlib.Path(release['rule_files']['grader_run']['path']).parent));import rubric
    spec=importlib.util.spec_from_file_location('frozen_negative_normalizer',release['rule_files']['negative_normalizer']['path']);norm=importlib.util.module_from_spec(spec);spec.loader.exec_module(norm)
    taskmap={t['id']:t for t in p['tasks']};preflight_links=[x for x in p['links'] if x['reference_id']==f['preflight_reference_order'][x['issue']]];preflight_ids=sorted({x['task_id'] for x in preflight_links});assert len(preflight_links)==30
    stage=DeepStage(OUT,f['stage_cap'],f['plan_sha256'],'two-seed-development-top-grade-v1')
    try:raw,selected,allocation=allocate_cost_only(stage,taskmap,p['links'],preflight_ids,f['target_conditions'],f['fallback_conditions'])
    finally:stage.close()
    save(OUT/'allocation.json',allocation);values={};aliases=0
    for tid in sorted(raw):
        t=taskmap[tid]
        r=raw[t['id']];okay=r.get('state')=='completed' and r.get('stop') not in ['length','max_tokens'];d=rubric.grade_result(r.get('text',''),t['source'],t['requirements']) if okay else {'valid':False,'grade':'U'}
        if not d['valid']:
            n=norm.normalize(r,t['source'],t['requirements'])
            if n is not None:d=n;aliases+=1
        values[t['id']]=d
    save(OUT/'decisions.remote.json',values)
    selected_links=[x for x in p['links'] if x['condition'] in selected]
    report={'development_only':True,'questions':5,'repetitions':[1,2],'selected_conditions':selected,'logical_pairs':len(selected_links),'physical_unique_requests':len(values),'grade_counts':dict(collections.Counter(values[x['task_id']]['grade'] for x in selected_links)),
        'negative_alias_normalizations':aliases,'charged_or_reserved':stage.spent,'measurement_rule_sha256':f['measurement_rule_sha256'],'reserved_questions_opened':False,'manuscript_modified':False,'overleaf_synced':False,
        'note':'New seed outcomes only. Merge seed0 only after identical measurement-rule hash verified; five questions remain the analysis units. Unselected direct preflight labels are retained but not treated as a complete direct comparison.'}
    save(OUT/'summary.json',report);print(json.dumps(report))


if __name__=='__main__':
    assert os.environ.get('SLURM_JOB_ID')
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','execute']);p.add_argument('--release',type=pathlib.Path);a=p.parse_args()
    if a.mode=='prepare':prepare(a.release)
    else:execute()
