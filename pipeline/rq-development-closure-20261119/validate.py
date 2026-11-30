"""Probability sample of references, complete single-case source assessment, fixed caps."""
from study_prompts import prompt as _prompt
import collections, concurrent.futures, fcntl, hashlib, json, os, pathlib, random, sys
import analyze
from core import parse
ROOT=analyze.OUT;OUT=ROOT/'probability-validation-v1';MODEL='deepseek-flash';CAP=.55
sys.path.insert(1,str(analyze.BASE.parent/'frontier-followup-20261117/code'))
RUBRIC=_prompt('rq-development-closure-20261119', 'validate.7.7')


def blocks(source):
    return source.splitlines(keepends=True) or ['']


def decision(text,source):
    try:
        row=parse(text);assert row['v'] in ['yes','no','unclear'];ss=blocks(source)
        if row['v']=='yes':
            a,b=row.get('s'),row.get('e');assert type(a) is type(b) is int and 0<=a<=b<len(ss)
            quote=''.join(ss[a:b+1]);assert quote and quote in source
            return {'value':True,'quote':quote,'start':a,'end':b}
        assert row.get('s') is None and row.get('e') is None
        return {'value':False if row['v']=='no' else None}
    except (ValueError,KeyError,AssertionError,TypeError):return {'value':None,'invalid_record':True}


def digest(o):return hashlib.sha256(json.dumps(o,sort_keys=True).encode()).hexdigest()


def save(p,o):
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(o,indent=2));tmp.replace(p)


def prepare():
    assert not OUT.exists();OUT.mkdir();(OUT/'decisions.remote').mkdir();(OUT/'raw.remote').mkdir()
    plan=json.loads((ROOT/'plan.remote.json').read_text());sample={};tasks=[]
    for fold,issue in enumerate(sorted(plan['references'])):
        rr=plan['references'][issue]['references'];rng=random.Random(202611190731+fold);chosen=rng.sample(rr,4);sample[issue]=[r['id'] for r in chosen]
        for index,ref in enumerate(chosen):
            for t in plan['tasks']:
                if t['issue']!=issue:continue
                tid=digest(['probability-validation-v1',t['task_id'],ref['id']]);tasks.append({'id':tid,'task_id':t['task_id'],'issue':issue,'rank':index,'reference':{'id':ref['id'],'text':ref['text']},'source':t['public']['source'],'kind':'bank'})
    controls=[]
    for c in plan['controls']:
        for ref in c['public']['references']:
            tid=digest(['validation-control',c['task_id'],ref['id']]);controls.append({'id':tid,'task_id':c['task_id'],'reference':ref,'source':c['public']['source'],'expected':c['expected'][ref['id']],'name':c['name'],'kind':'control'})
    # Fixed cost preflight uses only first-three-reference tasks; no outcome criteria.
    preflight=sorted([t for t in tasks if t['rank']<3],key=lambda t:digest(['cost-v1',t['id']]))[:20]
    freeze={'version':'probability-validation-v1','sample_seed':202611190731,'sample_design':'SRSWOR separately within five frozen development reference frames; fixed random ordering, target n=4, cost-only fallback n=3.',
        'population_sizes':{str(i):len(plan['references'][issue]['references']) for i,issue in enumerate(sorted(sample))},'cap':CAP,'max_tokens':128,
        'sample_sha256':digest(sample),'candidate_tasks':len(tasks),'controls':len(controls),
        'allocation_rule':'After fixed cost preflight, use n=4 if mean observed per-query cost times all n4 tasks times1.15 plus control/preflight charges <=.55, otherwise n=3. No validation labels inspected for allocation.',
        'estimator':'Known auxiliary population outcome mean plus SRS mean single-case-minus-auxiliary reference outcome residual; macro average across five fixed questions. Shared-agent dependence retained.',
        'code_sha256':{n:hashlib.sha256((pathlib.Path(__file__).parent/n).read_bytes()).hexdigest() for n in ['validate.py','estimate.py','core.py']},'rubric':RUBRIC,'no_semantic_retries':True,'reserved_questions_opened':False}
    save(OUT/'plan.remote.json',{'sample':sample,'tasks':tasks,'controls':controls,'preflight_ids':[t['id'] for t in preflight]});save(OUT/'freeze.json',freeze)
    save(OUT/'preparation-summary.json',{k:v for k,v in freeze.items() if k!='rubric'});save(OUT/'budget.json',{'cap':CAP,'charged_or_reserved':0.,'requests':{}})


def execute(t):
    from run import Client,reserve
    p=OUT/'decisions.remote'/(t['id']+'.json')
    if p.exists():return
    prompt=RUBRIC+'\nDATA:\n'+json.dumps({'reference':t['reference']['text'],'source_blocks':{str(i):s for i,s in enumerate(blocks(t['source']))}})
    body={'model':MODEL,'max_tokens':128,'messages':[{'role':'user','content':prompt}],'thinking':{'type':'disabled'}};amount=reserve(body,MODEL)
    with (OUT/'budget.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);b=json.loads((OUT/'budget.json').read_text())
        if t['id'] in b['requests'] or b['charged_or_reserved']+amount>b['cap']:return
        b['charged_or_reserved']+=amount;b['requests'][t['id']]={'state':'reserved','amount':amount};save(OUT/'budget.json',b)
    raw=None
    try:
        raw=Client().call(MODEL,prompt,128,'rq-probability-validation-v1:'+t['id']);r=decision(raw['text'],t['source']);r.update(stop=raw['stop'],cost=raw['cost_upper_usd']);save(OUT/'raw.remote'/(t['id']+'.json'),raw)
    except Exception as e:r={'value':None,'error_type':type(e).__name__}
    with (OUT/'budget.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);b=json.loads((OUT/'budget.json').read_text());actual=raw['cost_upper_usd'] if raw else amount
        b['charged_or_reserved']+=actual-amount;b['requests'][t['id']]={'state':'complete' if raw else 'unresolved','amount':actual};save(OUT/'budget.json',b)
    save(p,r)


def batch(tasks,phase):
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for f in concurrent.futures.as_completed([pool.submit(execute,t) for t in tasks]):
            f.result();b=json.loads((OUT/'budget.json').read_text());save(OUT/'status.json',{'phase':phase,'decision_files':len(list((OUT/'decisions.remote').glob('*.json'))),'charged_or_reserved':b['charged_or_reserved'],'cap':CAP})


def main():
    assert os.environ.get('SLURM_JOB_ID');prepare();plan=json.loads((OUT/'plan.remote.json').read_text());byid={t['id']:t for t in plan['tasks']}
    batch(plan['controls'],'controls');batch([byid[x] for x in plan['preflight_ids']],'cost_preflight')
    costs=[json.loads((OUT/'decisions.remote'/(x+'.json')).read_text()).get('cost',0.) for x in plan['preflight_ids'] if (OUT/'decisions.remote'/(x+'.json')).exists()]
    mean=sum(costs)/len(costs);b=json.loads((OUT/'budget.json').read_text());forecast=mean*len(plan['tasks'])*1.15+b['charged_or_reserved'];n=4 if forecast<=CAP else 3
    allocation={'n_per_question':n,'inclusion_probability':{str(i):n/N for i,N in enumerate([len(plan2['references'][q]['references']) for plan2 in [json.loads((ROOT/'plan.remote.json').read_text())] for q in sorted(plan2['references'])])},
        'mean_preflight_cost':mean,'n4_conservative_forecast':forecast,'allocation_uses_cost_only':True}
    save(OUT/'allocation.json',allocation);active=[t for t in plan['tasks'] if t['rank']<n];batch(active,'complete_probability_sample')
    controls=[]
    for t in plan['controls']:
        p=OUT/'decisions.remote'/(t['id']+'.json');v=json.loads(p.read_text()).get('value') if p.exists() else None
        if v is not t['expected']:controls.append({'case':t['name'],'reference':t['reference']['id'],'expected':t['expected'],'observed':v})
    summary={'expected_bank_queries':len(active),'completed_bank_queries':sum((OUT/'decisions.remote'/(t['id']+'.json')).exists() for t in active),
        'unresolved_bank_queries':sum(not (OUT/'decisions.remote'/(t['id']+'.json')).exists() or json.loads((OUT/'decisions.remote'/(t['id']+'.json')).read_text()).get('value') is None for t in active),
        'controls':len(plan['controls']),'control_errors':controls,'n_per_question':n,'charged_or_reserved':json.loads((OUT/'budget.json').read_text())['charged_or_reserved'],'cap':CAP}
    save(OUT/'summary.json',summary);print(json.dumps(summary))


if __name__=='__main__':main()
