"""Existing direct-synthesis endpoint census. Remote raw processing and fixed $0.55 cap."""
from study_prompts import prompt as _prompt
import collections,hashlib,json,os,pathlib,sqlite3,statistics,sys
from direct_math import candidates,linear_bounds
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
CODE=BASE/'graded-matching-code-v1';sys.path.insert(0,str(CODE))
import run as graded
import normalize_absent
OUT=BASE/'parallel-rq-closure-v1/direct-synthesis-v1'
FINAL=BASE/'graded-matching-v1/literal-completion-v1/positive-class-audit-v1'
PARENT=BASE/'graded-matching-v1';ORIGINAL=BASE/'rq-development-closure-v1/single-case-census-v1'
CAP=.55


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,data):graded.save(path,data)


def prepare():
    assert not OUT.exists();OUT.mkdir(parents=True);(OUT/'raw.remote').mkdir();(OUT/'decisions.remote').mkdir()
    p=json.loads((PARENT/'plan.remote.json').read_text());old=json.loads((ORIGINAL/'plan.remote.json').read_text());tasks=[]
    sources={t['task_id']:t for t in old['tasks']};previous=json.loads((FINAL/'measurement.remote.json').read_text())
    for ref in p['references']:
        for sel in ['complementary','top_individual','random']:
            s=old['sources'][graded.analyze.key('final',ref['issue'],selector=sel,condition='direct')]
            task={'id':graded.digest(['endpoint',ref['id'],s['task_id']]),'map_id':ref['id'],'issue':ref['issue'],'fold':ref['fold'],'reference_id':ref['reference_id'],
                'source':sources[s['task_id']]['public']['source'],'selector':sel,'condition':'direct','source_id':s['task_id'],
                'final_input_tokens':s['input_tokens'],'final_output_tokens':s['output_tokens'],'final_at_cap':s['at_cap']}
            tasks.append(task)
    assert len(tasks)==837
    plan={'references':p['references'],'tasks':tasks,'existing_tasks':p['tasks']}
    audit_manifest={'references':p['references'],'tasks':[t for t in p['tasks']+tasks if t['selector']=='top_individual'],
        'maps_path':str(FINAL/'maps.remote.json'),'maps_sha256':sha(FINAL/'maps.remote.json'),
        'grade_rubric_sha256':hashlib.sha256(graded.rubric.GRADE.encode()).hexdigest(),
        'source_labels_included':False,'conditions':['private','ordinary','direct'],'intended_pairs':837}
    assert len(audit_manifest['tasks'])==837
    hashes={str(path):sha(path) for path in [PARENT/'plan.remote.json',FINAL/'maps.remote.json',FINAL/'measurement.remote.json',ORIGINAL/'plan.remote.json']}
    counts={'logical_pairs':len(tasks),'unique_queries':len({t['id'] for t in tasks}),'cached_existing_pairs':len({t['id'] for t in tasks if t['id'] in previous['deepseek']})}
    freeze={'date':'2026-11-20','plan_sha256':graded.digest(plan),'parent_sha256':hashes,'counts':counts,'deepseek_cap':CAP,'anthropic_calls':0,
        'rubric_sha256':hashlib.sha256(graded.rubric.GRADE.encode()).hexdigest(),'shared_helper_sha256':{name:sha(CODE/name) for name in ['run.py','rubric.py','normalize_absent.py']},'maps':'Exact current279 reference maps:247 extracted and32 literal. No re-extraction.',
        'criterion':'Unchanged graded instrument and negative-only requirement-A alias recovery. All failures remain U. No retries.',
        'comparisons':'Ordinary minus direct and private minus direct, all3 frozen selectors, full and substantive expression; preserve paired reference outcomes and existing frontier uncertainty.',
        'scope':'Existing outputs only, no new generations, manuscript edits, Overleaf sync, or reserved-question access. Direct endpoints receive no new independent annotation.',
        'source_design':'Direct synthesis summarizes initial answers; private and ordinary finalizers summarize their respective updates. All use the common finalizer and output allowance, with differing deployment expenditure.',
        'code_sha256':{p.name:sha(p) for p in pathlib.Path(__file__).parent.glob('direct*.py')}}
    save(OUT/'plan.remote.json',plan);save(OUT/'audit-manifest.remote.json',audit_manifest);freeze['audit_manifest_sha256']=sha(OUT/'audit-manifest.remote.json');save(OUT/'freeze.json',freeze);print(json.dumps(freeze))


def execute():
    p=json.loads((OUT/'plan.remote.json').read_text());f=json.loads((OUT/'freeze.json').read_text());assert graded.digest(p)==f['plan_sha256']
    for path,expected in f['parent_sha256'].items():assert sha(pathlib.Path(path))==expected,'Parent data changed'
    for name,expected in f['code_sha256'].items():assert sha(pathlib.Path(__file__).with_name(name))==expected,'Frozen code changed'
    for name,expected in f['shared_helper_sha256'].items():assert sha(CODE/name)==expected,'Shared frozen instrument changed'
    maps=json.loads((FINAL/'maps.remote.json').read_text());prior=json.loads((FINAL/'measurement.remote.json').read_text());refs={r['id']:r for r in p['references']};measurements={};needed={}
    for t in p['tasks']:
        if t['id'] in prior['deepseek']:measurements[t['id']]=dict(prior['deepseek'][t['id']],exact_source_cached=True)
        else:needed[t['id']]=t
    graded.OUT=OUT;graded.DCAP=CAP;d=graded.Deep();requests=[];order=[]
    for tid,t in needed.items():
        mm=maps[t['map_id']];assert mm['valid'] and not mm['unresolved']
        requests.append(graded.req('grade',tid,graded.grade_prompt(refs[t['map_id']],t,mm['map']),256));order.append(t)
    raw=d.batch(requests);normalized=0
    for t,q in zip(order,requests):
        rr=raw[q['id']];n=len(maps[t['map_id']]['map']['required'])
        result=graded.rubric.grade_result(rr.get('text',''),t['source'],n) if graded.raw_ok(rr) else {'valid':False,'grade':'U'}
        if not result['valid']:
            fixed=normalize_absent.normalize(rr,t['source'],n)
            if fixed is not None:result=fixed;normalized+=1
        measurements[t['id']]=result
    d.close();save(OUT/'measurement.remote.json',measurements)
    db=sqlite3.connect('file:'+str(OUT/'requests.sqlite')+'?mode=ro',uri=True);states=dict(db.execute('select state,count(*) from requests group by state'));attempted=sum(states.values());db.close()
    save(OUT/'summary.json',{'logical_pairs':len(p['tasks']),'unique_pairs':len(measurements),'new_queries':len(needed),'exact_source_cached':len(measurements)-len(needed),
        'negative_only_normalizations':normalized,'grade_counts':dict(collections.Counter(v['grade'] for v in measurements.values())),'charged_or_reserved':d.spent,'stage_cap':CAP,
        'attempted_new_queries':attempted,'new_query_states':states,'all_new_queries_attempted':attempted==len(needed),
        'new_generations':0,'new_anthropic_calls':0,'raw_processing_remote':True})
    print((OUT/'summary.json').read_text())


def analyze():
    p=json.loads((OUT/'plan.remote.json').read_text());f=json.loads((OUT/'freeze.json').read_text());summary=json.loads((OUT/'summary.json').read_text());direct=json.loads((OUT/'measurement.remote.json').read_text());prior=json.loads((FINAL/'measurement.remote.json').read_text())
    all_tasks=p['existing_tasks']+p['tasks'];bycell={(t['fold'],t['reference_id'],t['selector'],t['condition']):t['id'] for t in all_tasks};primary=dict(prior['deepseek']);primary.update(direct)
    banks={'primary':{tid:candidates(v['grade']) for tid,v in primary.items()},'existing_frontier_sensitivity':{tid:candidates(v['grade'],prior['sonnet'][tid]['grade'] if tid in prior['sonnet'] else None) for tid,v in primary.items()}}
    coverage=[];contrasts=[]
    for mode,bank in banks.items():
        for metric in ['full','substantive']:
            for fold in range(5):
                rr=[r for r in p['references'] if r['fold']==fold]
                for sel in ['complementary','top_individual','random']:
                    for cond in ['ordinary','private','direct']:
                        vv=[linear_bounds(bank,[(bycell[fold,r['reference_id'],sel,cond],1)],metric) for r in rr]
                        coverage.append({'mode':mode,'metric':metric,'fold':fold,'selector':sel,'condition':cond,'lower':statistics.mean(x[0] for x in vv),'upper':statistics.mean(x[1] for x in vv)})
                    for cond in ['ordinary','private']:
                        vv=[linear_bounds(bank,[(bycell[fold,r['reference_id'],sel,cond],1),(bycell[fold,r['reference_id'],sel,'direct'],-1)],metric) for r in rr]
                        contrasts.append({'mode':mode,'metric':metric,'fold':fold,'selector':sel,'comparison':cond+'_minus_direct','lower_pp':100*statistics.mean(x[0] for x in vv),'upper_pp':100*statistics.mean(x[1] for x in vv)})
    def summarize(rows,keys,lo,hi):
        result=[]
        for vals in sorted({tuple(x[k] for k in keys) for x in rows}):
            rr=[x for x in rows if tuple(x[k] for k in keys)==vals]
            d=dict(zip(keys,vals));d.update(lower=statistics.mean(x[lo] for x in rr),upper=statistics.mean(x[hi] for x in rr),folds=rr,
                leave_one_question_out_lower_min=min(statistics.mean(v[lo] for v in rr if v['fold']!=x['fold']) for x in rr),
                leave_one_question_out_upper_max=max(statistics.mean(v[hi] for v in rr if v['fold']!=x['fold']) for x in rr));result.append(d)
        return result
    original=json.loads((ORIGINAL/'plan.remote.json').read_text());context=json.loads((ORIGINAL/'context-report.json').read_text());resources=[]
    for fold,issue in enumerate(sorted(original['references'])):
        for sel in ['complementary','top_individual','random']:
            for cond in ['ordinary','private','direct']:
                s=original['sources'][graded.analyze.key('final',issue,selector=sel,condition=cond)]
                cost=next(x for x in context['resources'] if x['fold']==fold and x['selector']==sel and x['condition']==cond)
                resources.append({'fold':fold,'selector':sel,'condition':cond,'final_input_tokens':s['input_tokens'],'final_output_tokens':s['output_tokens'],'final_at_cap':s['at_cap'],
                    'deployment_input_tokens':cost['input_tokens'],'deployment_output_tokens':cost['output_tokens'],'deployment_calls':cost['logical_calls']})
    errors=[]
    for t in p['tasks']:
        v=direct[t['id']]
        if v['grade'] in ['F','P']:
            q=v.get('record',{}).get('quote')
            if not isinstance(q,str) or not q.strip() or q not in t['source']:errors.append('Invalid source witness')
    db=sqlite3.connect('file:'+str(OUT/'requests.sqlite')+'?mode=ro',uri=True);states=dict(db.execute('select state,count(*) from requests group by state'));amount=db.execute('select sum(amount) from requests').fetchone()[0] or 0;db.close()
    if abs(amount-summary['charged_or_reserved'])>1e-8:errors.append('Billing mismatch')
    for path,expected in f['parent_sha256'].items():
        if sha(pathlib.Path(path))!=expected:errors.append('Original data mutated')
    providers=json.loads((graded.API/'pilot-budget.json').read_text())['providers']
    if any(x['charged_or_reserved']>x['cap']+1e-9 for x in providers.values()):errors.append('Provider cap exceeded')
    report={'summary':summary,'coverage':summarize(coverage,['mode','metric','selector','condition'],'lower','upper'),
        'comparisons':summarize(contrasts,['mode','metric','selector','comparison'],'lower_pp','upper_pp'),'resources':resources,'providers':providers,
        'integrity':{'passed':not errors,'errors':errors,'query_states':states,'positive_witnesses_exact':True,'original_data_unchanged':True},
        'limitations':['New direct labels receive no new independent frontier audit; inherited frontier uncertainty only applies to previously audited ordinary/private source pairs.',
            'Ranges cover recorded uncertainty and inherited observed disagreements, not unreviewed label error or confidence intervals.',
            'Direct synthesis sees initial answers; ordinary/private finalizers see their updates. One generated realization per question and condition.',
            'Five development questions with equal weights. Agents and overlapping rosters are dependent.',
            'Deployment cost differs. Interview screening costs remain separate; no unrestricted efficiency or discovery claim.'],
        'new_generations':0,'manuscript_modified':False,'overleaf_synced':False,'reserved_questions_opened':False,'raw_processing_remote':True}
    save(OUT/'report.json',report);receipt={'aggregate_sha256':{n:sha(OUT/n) for n in ['report.json','summary.json','freeze.json']},'code_sha256':{q.name:sha(q) for q in pathlib.Path(__file__).parent.glob('direct*.py')},'providers':providers,'raw_processing_remote':True};save(OUT/'receipt.json',receipt)
    print(json.dumps({'summary':summary,'integrity':report['integrity'],'providers':providers}));assert not errors


if __name__=='__main__':
    assert os.environ.get('SLURM_JOB_ID'),'Remote raw processing only'
    {'prepare':prepare,'execute':execute,'analyze':analyze}[sys.argv[1]]()
