"""Remote matching-disagreement closure. Frozen diagnostics, probability audit, no relabeling."""
import collections,hashlib,json,os,pathlib,random,sys
import diagnostic
import analyze,validate,measure
from core import parse
# measure installed the shared provider client's directory at index 1.
import importlib.util
spec=importlib.util.spec_from_file_location('provider_client',measure.API/'code/run.py')
clientmod=importlib.util.module_from_spec(spec);spec.loader.exec_module(clientmod)
Client=clientmod.Client;reserve=clientmod.reserve;digest=analyze.digest
BASE=analyze.BASE;OLD=analyze.OUT/'single-case-census-v1';OUT=BASE/'matching-resolution-v1'
CAPS={'deepseek':.50,'anthropic':.70}


def save(p,d):
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(d,indent=2));tmp.replace(p)


def prepare():
    assert not OUT.exists();OUT.mkdir();(OUT/'decisions.remote').mkdir();(OUT/'raw.remote').mkdir()
    p=json.loads((OLD/'plan.remote.json').read_text());tasks={t['task_id']:t for t in p['tasks']}
    selection=json.loads((OLD/'audit-selection.remote.json').read_text());audit=json.loads((OLD/'audit-summary.json').read_text())
    assert digest(selection)==json.loads((OLD/'audit-freeze.json').read_text())['sample_sha256']
    assert len(selection)==len(audit['results'])==100
    labels={tid:json.loads((OLD/'decisions'/(tid+'.json')).read_text())['values'] for tid in tasks}
    oldledger=json.loads((measure.API/'pilot-budget.json').read_text());mismatches=[];served=collections.Counter();stops=collections.Counter()
    for i,(row,vote) in enumerate(zip(selection,audit['results'])):
        t=tasks[row['task_id']];ref=next(r for r in t['public']['references'] if r['id']==row['reference_id'])
        prompt=validate.RUBRIC+'\nDATA:\n'+json.dumps({'reference':ref['text'],'source_blocks':{str(j):s for j,s in enumerate(validate.blocks(t['public']['source']))}})
        body={'model':'claude-sonnet-5-5','max_tokens':1024,'messages':[{'role':'user','content':prompt}],'output_config':{'effort':'low'}}
        key=digest(['rq-single-case-census-audit-v1:'+str(i),body]);raw=json.loads((measure.API/'calls'/(key+'.json')).read_text())
        parsed=validate.decision(raw['text'],t['public']['source'])
        if raw['prompt']!=prompt or parsed['value']!=vote.get('secondary') or labels[row['task_id']][row['reference_id']]!=row['primary']:mismatches.append(i)
        served[str(raw.get('served_model'))]+=1;stops[raw['stop']]+=1
    transport={'audits_checked':100,'prompt_source_label_mismatches':mismatches,'served_models':dict(served),'stop_reasons':dict(stops),
               'parent_plan_sha256':hashlib.sha256((OLD/'plan.remote.json').read_bytes()).hexdigest(),'no_API_calls':True}
    save(OUT/'transport-check.json',transport);assert not mismatches,'Identity/transport failure: stop before model calls'
    excluded={(r['task_id'],r['reference_id']) for r in selection}
    excluded.update((r['task_id'],r['reference_id']) for r in json.loads((analyze.OUT/'audit-selection.remote.json').read_text()))
    priorrefs=json.loads((analyze.OUT/'probability-validation-v1/plan.remote.json').read_text())['sample']
    # All four previously sampled references excluded; no earlier secondary decision is reused as a fresh audit.
    fresh=[];strata=[]
    for fold,issue in enumerate(sorted(p['references'])):
        for polarity in [True,False]:
            pool=sorted((tid,rid) for tid,t in tasks.items() if t['issue']==issue for rid,v in labels[tid].items() if v is polarity and (tid,rid) not in excluded and rid not in priorrefs[issue])
            chosen=random.Random(202611200304+fold*2+int(polarity)).sample(pool,10)
            fresh.extend({'task_id':tid,'reference_id':rid,'fold':fold,'primary':polarity,'sampling_class':'probability_positive' if polarity else 'probability_negative'} for tid,rid in chosen)
            strata.append({'fold':fold,'primary':polarity,'population':len(pool),'sample':10,'inclusion_probability':10/len(pool)})
    disputed=[i for i,(r,v) in enumerate(zip(selection,audit['results'])) if v.get('secondary') is None or v.get('secondary')!=r['primary']]
    exceptional=[i for i in disputed if selection[i]['primary'] is False]
    positive=[i for i in disputed if selection[i]['primary'] is True]
    opus=sorted(exceptional+random.Random(202611200307).sample(positive,20-len(exceptional)))
    requests=[]
    def add(kind,row,model,cap,tag):
        t=tasks[row['task_id']];ref=next(r for r in t['public']['references'] if r['id']==row['reference_id'])
        requests.append({'id':digest([kind,tag,row,model]),'kind':kind,'metadata':row,'reference':ref['text'],'source':t['public']['source'],'model':model,'max_tokens':cap,'tag':tag})
    for i,row in enumerate(fresh):add('probability',row,'claude-sonnet-5-5',1024,'fresh:'+str(i))
    for i,row in enumerate(selection):add('diagnostic',dict(row,old_audit_index=i),'deepseek-flash',1536,'explain-deepseek:'+str(i))
    for i in opus:add('diagnostic',dict(selection[i],old_audit_index=i),'claude-opus-5-5',1024,'explain-opus:'+str(i))
    # Whole-reference controls only, one physical source for each synthetic case name.
    used=set()
    for t in p['controls']:
        if t['name'] in used:continue
        used.add(t['name']);ref=t['public']['references'][0];assert ref['id']=='r00'
        requests.append({'id':digest(['control',t['name']]),'kind':'control','metadata':{'name':t['name'],'expected':t['expected']['r00']},'reference':ref['text'],'source':t['public']['source'],'model':'claude-sonnet-5-5','max_tokens':1024,'tag':'control:'+t['name']})
    freeze={'date':'2026-11-20','requests':dict(collections.Counter(r['kind']+':'+r['model'] for r in requests)),
        'caps':CAPS,'provider_caps':{'deepseek':11,'anthropic':51},'starting_account':oldledger['providers'],
        'strata':strata,'requests_sha256':digest(requests),'transport_checked':True,'diagnostic_opus_cases':20,
        'primary_labels_replaced':False,'reserved_questions_opened':False,'new_generations':0,
        'scientific_claims':'No RQ effect chosen or validated by agreement alone. Diagnostic votes explain disagreement, not primary relabeling. Probability audit estimates cross-judge agreement within the eligible source-pair frame, not human accuracy or society-union accuracy.',
        'freeze_timing':'Before any new labels. Fixed seeds, no semantic retries, no new reference sample allocation based on outcomes.',
        'code_sha256':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in pathlib.Path(__file__).parent.glob('*.py')}}
    save(OUT/'plan.remote.json',{'requests':requests,'strata':strata});save(OUT/'freeze.json',freeze);save(OUT/'budget.json',{'charged_or_reserved':{'deepseek':0.,'anthropic':0.},'entries':{}})
    print(json.dumps({'freeze':freeze,'transport':transport}))


def execute():
    plan=json.loads((OUT/'plan.remote.json').read_text());freeze=json.loads((OUT/'freeze.json').read_text());assert digest(plan['requests'])==freeze['requests_sha256']
    for name,sha in freeze['code_sha256'].items():assert hashlib.sha256(pathlib.Path(__file__).with_name(name).read_bytes()).hexdigest()==sha
    # Interleave request families so a cost refusal cannot masquerade as one completed phase.
    requests=sorted(plan['requests'],key=lambda r:(int(r['tag'].rsplit(':',1)[-1]) if r['tag'].rsplit(':',1)[-1].isdigit() else -1,r['kind'],r['model']))
    client=Client();b=json.loads((OUT/'budget.json').read_text())
    for count,r in enumerate(requests):
        if r['id'] in b['entries']:continue
        rub=diagnostic.RUBRIC if r['kind']=='diagnostic' else validate.RUBRIC
        prompt=rub+'\nDATA:\n'+json.dumps({'reference':r['reference'],'source_blocks':{str(j):s for j,s in enumerate(validate.blocks(r['source']))}})
        model=r['model'];prov=clientmod.provider(model);body={'model':model,'max_tokens':r['max_tokens'],'messages':[{'role':'user','content':prompt}]}
        if prov=='anthropic':body['output_config']={'effort':'low'}
        else:body['thinking']={'type':'disabled'}
        held=reserve(body,model)
        if b['charged_or_reserved'][prov]+held>CAPS[prov]:
            b['entries'][r['id']]={'state':'stage_budget_unresolved','amount':0};save(OUT/'budget.json',b);continue
        b['charged_or_reserved'][prov]+=held;b['entries'][r['id']]={'state':'reserved','amount':held};save(OUT/'budget.json',b)
        raw=None
        try:
            raw=client.call(model,prompt,r['max_tokens'],'matching-resolution-v1:'+r['tag']);save(OUT/'raw.remote'/(r['id']+'.json'),raw)
            result=diagnostic.project(raw['text'],r['reference'],r['source']) if r['kind']=='diagnostic' else validate.decision(raw['text'],r['source'])
            result.update(state='measured',stop=raw['stop'],served_model=raw.get('served_model'))
            if raw['stop'] in ['max_tokens','length']:result.update(capped=True)
        except Exception as e:result={'state':'unresolved','error_type':type(e).__name__}
        actual=raw['cost_upper_usd'] if raw else held;b['charged_or_reserved'][prov]+=actual-held
        b['entries'][r['id']]={'state':result['state'],'amount':actual};save(OUT/'budget.json',b);save(OUT/'decisions.remote'/(r['id']+'.json'),result)
        save(OUT/'status.json',{'attempted':len(b['entries']),'expected':len(requests),'charged_or_reserved':b['charged_or_reserved'],'states':dict(collections.Counter(e['state'] for e in b['entries'].values()))})
    print(json.dumps({'attempted':len(b['entries']),'expected':len(requests),'charged_or_reserved':b['charged_or_reserved']}))


if __name__=='__main__':
    assert os.environ.get('SLURM_JOB_ID'),'Remote cluster processing required'
    {'prepare':prepare,'execute':execute}[sys.argv[1]]()
