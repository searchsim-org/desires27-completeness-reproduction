"""Remote graded endpoint census and independent complete-reference audit; fixed caps."""
from study_prompts import prompt as _prompt
import collections,concurrent.futures,fcntl,hashlib,importlib.util,json,os,pathlib,random,sqlite3,sys,time,urllib.request
import rubric
BASE=pathlib.Path('__COMPLETENESS_ARCHIVE__/interview-design-20261118')
sys.path.insert(1,str(BASE/'rq-closure-code-v1'))
import analyze
API=BASE.parent/'frontier-followup-20261117'
spec=importlib.util.spec_from_file_location('provider_client',API/'code/run.py');provider=importlib.util.module_from_spec(spec);spec.loader.exec_module(provider)
OUT=BASE/'graded-matching-v1';OLD=analyze.OUT/'single-case-census-v1';DCAP=1.40;ACAP=.255


def save(p,v):
    t=p.with_suffix('.tmp');t.write_text(json.dumps(v,indent=2));t.replace(p)
def digest(v):return analyze.digest(v)


def prepare():
    assert not OUT.exists();OUT.mkdir();(OUT/'raw.remote').mkdir();(OUT/'decisions.remote').mkdir()
    old=json.loads((OLD/'plan.remote.json').read_text());refs=[];tasks=[];controls=[];excluded=collections.defaultdict(set)
    prior=json.loads((analyze.OUT/'probability-validation-v1/plan.remote.json').read_text())['sample']
    for issue,ids in prior.items():excluded[issue].update(ids)
    for path in [analyze.OUT/'audit-selection.remote.json',OLD/'audit-selection.remote.json']:
        for a in json.loads(path.read_text()):
            t=next(t for t in old['tasks'] if t['task_id']==a['task_id']);excluded[t['issue']].add(a['reference_id'])
    issues=sorted(old['references']);sample={};population={}
    for a in json.loads((BASE/'matching-resolution-v1/plan.remote.json').read_text())['requests']:
        if a['kind']!='control':excluded[issues[a['metadata']['fold']]].add(a['metadata']['reference_id'])
    for fold,issue in enumerate(issues):
        frame=old['references'][issue];eligible=sorted(r['id'] for r in frame['references'] if r['id'] not in excluded[issue]);assert len(eligible)>=4,'Not enough untouched development references'
        sample[issue]=random.Random(202611200611+fold).sample(eligible,4);population[issue]=len(eligible)
        for ref in frame['references']:
            rid=digest(['reference',issue,ref['id']]);refs.append({'id':rid,'issue':issue,'fold':fold,'reference_id':ref['id'],'reference':ref['text'],'question':frame['question']})
            for sel in ['complementary','top_individual','random']:
                for cond in ['private','ordinary']:
                    s=old['sources'][analyze.key('final',issue,selector=sel,condition=cond)]
                    source=next(t for t in old['tasks'] if t['task_id']==s['task_id'])['public']['source']
                    tasks.append({'id':digest(['endpoint',rid,s['task_id']]),'map_id':rid,'issue':issue,'fold':fold,'reference_id':ref['id'],'source':source,'selector':sel,'condition':cond,'source_id':s['task_id']})
    used=set()
    for t in old['controls']:
        if t['name'] in used:continue
        used.add(t['name']);ref=t['public']['references'][0]['text'];full=t['expected']['r00'];partial=any(v is True for k,v in t['expected'].items() if k!='r00')
        controls.append({'id':digest(['graded-control',t['name']]),'name':t['name'],'reference':ref,'question':_prompt('graded-matching-20261120', 'run.42.111'),'source':t['public']['source'],'expected':'F' if full else 'P' if partial else 'A'})
    plan={'references':refs,'tasks':tasks,'controls':controls,'audit_order':sample,'eligible_reference_counts':population}
    start=json.loads((API/'pilot-budget.json').read_text())['providers']
    freeze={'date':'2026-11-20','plan_sha256':digest(plan),'endpoint_pairs':len(tasks),'reference_maps':len(refs),'controls':len(controls),
        'deepseek_cap':DCAP,'anthropic_cap':ACAP,'starting_providers':start,'provider_caps':{'deepseek':11,'anthropic':51},
        'audit':_prompt('graded-matching-20261120', 'run.47.16'),
        'allocation':_prompt('graded-matching-20261120', 'run.48.21'),
        'metrics':['full-position recall','substantive expression (full or partial), explicitly not complete recall'],
        'comparisons':'Complementary versus strongest-individual and random final answers, ordinary and private; selection-by-exposure difference. All fixed, development only.',
        'scope':'No new generations, reference changes, manuscript edits, sync or reserved questions. No initial/update scores mixed into the new endpoint instrument.',
        'validation':'All control grades reported. Full false positives are critical failures. Reference-map rejections and label disagreement remain unknown. Agreement alone is not human accuracy. Full census remains diagnostic if controls/maps fail.',
        'code_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in pathlib.Path(__file__).parent.glob('*.py')}}
    save(OUT/'plan.remote.json',plan);save(OUT/'freeze.json',freeze);save(OUT/'anthropic-budget.json',{'charged_or_reserved':0.,'entries':{}})
    print(json.dumps(freeze))


class Deep:
    def __init__(self):
        self.key=digest(['graded-matching-v1',json.loads((OUT/'freeze.json').read_text())['plan_sha256']])
        with (API/'provider-budget.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);l=json.loads((API/'pilot-budget.json').read_text())
            assert self.key not in l['calls'],'No blind group retry'
            assert l['providers']['deepseek']['charged_or_reserved']+DCAP<=11
            l['providers']['deepseek']['charged_or_reserved']+=DCAP;l['calls'][self.key]={'status':'reserved','entry_type':'budget_group','reserve_usd':DCAP,'tag':'graded-matching-v1'};save(API/'pilot-budget.json',l)
        self.db=sqlite3.connect(OUT/'requests.sqlite');self.db.execute('create table requests(id text primary key,kind text,state text,amount real,payload text)');self.db.commit()
        self.token=next(x.split('=',1)[1].strip() for x in pathlib.Path('__COMPLETENESS_CREDENTIAL_DIR__/deepseek.env').read_text().splitlines() if x.startswith('DEEPSEEK_API_KEY='))
        self.spent=0.
    def batch(self,requests):
        def network(r,body,held):
            try:
                req=urllib.request.Request('https://api.deepseek.com/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+self.token})
                with urllib.request.urlopen(req,timeout=180) as response:raw=json.load(response)
                usage=raw['usage'];cost=(usage.get('prompt_tokens',0)*.3+usage.get('completion_tokens',0)*1.2)/1e6;assert cost<=held
                payload={'text':raw['choices'][0]['message'].get('content') or '', 'stop':raw['choices'][0]['finish_reason'],'served_model':raw.get('model'),'cost':cost,'raw':raw}
                save(OUT/'raw.remote'/('d-'+r['id']+'.json'),payload);return r,'completed',cost,payload
            except Exception as e:return r,'network_unresolved',held,{'error_type':type(e).__name__}
        result={}
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            for off in range(0,len(requests),16):
                work=[]
                for r in requests[off:off+16]:
                    body={'model':'deepseek-flash','max_tokens':r['max_tokens'],'messages':[{'role':'user','content':r['prompt']}],'thinking':{'type':'disabled'}};held=provider.reserve(body,'deepseek-flash')
                    if self.spent+held>DCAP:result[r['id']]={'state':'budget_unresolved'};continue
                    self.spent+=held;self.db.execute('insert into requests values(?,?,?,?,?)',(r['id'],r['kind'],'reserved',held,None));work.append((r,body,held))
                self.db.commit()
                for f in concurrent.futures.as_completed([pool.submit(network,*w) for w in work]):
                    r,state,cost,payload=f.result();held=self.db.execute('select amount from requests where id=?',(r['id'],)).fetchone()[0];self.spent+=cost-held
                    self.db.execute('update requests set state=?,amount=?,payload=? where id=?',(state,cost,json.dumps(payload),r['id']));payload['state']=state;result[r['id']]=payload
                self.db.commit();save(OUT/'status.json',{'phase':requests[0]['kind'] if requests else 'empty','deepseek_spent':self.spent,'recorded':self.db.execute('select count(*) from requests').fetchone()[0]})
        return result
    def close(self):
        self.db.close()
        with (API/'provider-budget.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);l=json.loads((API/'pilot-budget.json').read_text());l['providers']['deepseek']['charged_or_reserved']+=self.spent-DCAP;l['calls'][self.key].update(status='completed',cost_upper_usd=self.spent);save(API/'pilot-budget.json',l)


def req(kind,ident,prompt,cap):return {'id':digest([kind,ident]),'kind':kind,'prompt':prompt,'max_tokens':cap}
def map_prompt(r):return rubric.MAP+'\n'+json.dumps({'question':r['question'],'reference_words':dict(enumerate(rubric.words(r['reference'])))})
def grade_prompt(r,t,m):return rubric.GRADE+'\n'+json.dumps({'question':r['question'],'reference':r['reference'],'requirements':dict(enumerate(x['t'] for x in m['required'])),'source_blocks':dict(enumerate(t['source'].splitlines(keepends=True) or ['']))})
def raw_ok(raw):return raw.get('state') in ['completed','measured'] and raw.get('stop') not in ['length','max_tokens']


def anthropic(r):
    b=json.loads((OUT/'anthropic-budget.json').read_text());body={'model':'claude-sonnet-5-5','max_tokens':r['max_tokens'],'messages':[{'role':'user','content':r['prompt']}],'output_config':{'effort':'low'}};held=provider.reserve(body,'claude-sonnet-5-5')
    if b['charged_or_reserved']+held>ACAP:return {'state':'budget_unresolved'}
    assert r['id'] not in b['entries'],'No annotation retry'
    b['charged_or_reserved']+=held;b['entries'][r['id']]={'state':'reserved','amount':held};save(OUT/'anthropic-budget.json',b);raw=None
    try:
        raw=provider.Client().call('claude-sonnet-5-5',r['prompt'],r['max_tokens'],'graded-matching-v1:'+r['id']);save(OUT/'raw.remote'/('a-'+r['id']+'.json'),raw);out=dict(raw,state='measured',cost=raw['cost_upper_usd'])
    except Exception as e:out={'state':'network_unresolved','error_type':type(e).__name__}
    actual=raw['cost_upper_usd'] if raw else held;b['charged_or_reserved']+=actual-held;b['entries'][r['id']]={'state':out['state'],'amount':actual};save(OUT/'anthropic-budget.json',b);return out


def execute():
    p=json.loads((OUT/'plan.remote.json').read_text());freeze=json.loads((OUT/'freeze.json').read_text());assert digest(p)==freeze['plan_sha256']
    for name,sha in freeze['code_sha256'].items():assert hashlib.sha256(pathlib.Path(__file__).with_name(name).read_bytes()).hexdigest()==sha
    d=Deep();maps={};refs={r['id']:r for r in p['references']};measurements={'deepseek':{},'sonnet':{}};controls=[];map_audits={}
    mr=[req('map',r['id'],map_prompt(r),512) for r in p['references']];rawmaps=d.batch(mr)
    for r,q in zip(p['references'],mr):
        raw=rawmaps[q['id']];maps[r['id']]=rubric.map_result(raw.get('text',''),r['reference']) if raw_ok(raw) else {'valid':False,'map':None,'unresolved':True}
    save(OUT/'maps.remote.json',maps)
    cr=[];cmap={}
    for c in p['controls']:
        m={'required':[{'t':c['reference']}],'optional':[],'unclear':False};cmap[c['id']]=m;cr.append(req('control',c['id'],grade_prompt(c,c,m),256))
    cd=d.batch(cr)
    for c,q in zip(p['controls'],cr):
        for judge,raw in [('deepseek',cd[q['id']]),('sonnet',anthropic(q))]:
            result=rubric.grade_result(raw.get('text',''),c['source'],1) if raw_ok(raw) else {'valid':False,'grade':'U'}
            controls.append({'name':c['name'],'judge':judge,'expected':c['expected'],'observed':result['grade'],'pass':result['grade']==c['expected'],'critical_false_full':result['grade']=='F' and c['expected']!='F'})
    save(OUT/'controls.json',controls)
    lr=[];eligible=[]
    for t in p['tasks']:
        m=maps[t['map_id']]
        if not m['valid'] or m['unresolved']:measurements['deepseek'][t['id']]={'valid':False,'grade':'U','map_unresolved':True};continue
        lr.append(req('grade',t['id'],grade_prompt(refs[t['map_id']],t,m['map']),256));eligible.append(t)
    labels=d.batch(lr)
    for t,q in zip(eligible,lr):
        raw=labels[q['id']];result=rubric.grade_result(raw.get('text',''),t['source'],len(maps[t['map_id']]['map']['required'])) if raw_ok(raw) else {'valid':False,'grade':'U'}
        measurements['deepseek'][t['id']]=result
    d.close();save(OUT/'measurement.remote.json',measurements)
    # Cost-only first-reference preflight. Never inspect grade agreement to choose n.
    costs={'map':[],'grade':[]};audit_requests=[]
    for rank in range(4):
        if rank==1:
            spent=json.loads((OUT/'anthropic-budget.json').read_text())['charged_or_reserved'];cm=sum(costs['map'])/len(costs['map']);cg=sum(costs['grade'])/len(costs['grade'])
            forecasts={str(n):spent+1.10*((n-1)*5*cm+(n-1)*30*cg)+.01 for n in [4,3,2]};allowed=[n for n in [4,3,2] if forecasts[str(n)]<=ACAP];n=max(allowed) if allowed else 1
            save(OUT/'allocation.json',{'n_per_question':n,'forecast':forecasts,'cost_only':True,'stage_cap':ACAP,'target4_fallback3_or2':n>=2})
        if rank and rank>=n:break
        for issue,order in p['audit_order'].items():
            rid=order[rank];r=next(r for r in p['references'] if r['issue']==issue and r['reference_id']==rid);m=maps[r['id']]
            mq=req('map-audit',r['id'],rubric.AUDIT+'\n'+json.dumps({'question':r['question'],'reference':r['reference'],'map':m.get('map')}),128)
            raw=anthropic(mq)
            if rank==0:costs['map'].append(raw.get('cost',provider.reserve({'max_tokens':128,'messages':[{'role':'user','content':mq['prompt']}]},'claude-sonnet-5-5')))
            try:
                z=rubric.obj(raw['text']);assert raw_ok(raw) and all(type(z[k]) is bool for k in ['faithful','complete','binding','optional_safe','unclear']);valid=all(z[k] for k in ['faithful','complete','binding','optional_safe']) and not z['unclear']
            except (ValueError,KeyError,TypeError,AssertionError):z={};valid=False
            map_audits[r['id']]={'valid':valid,'audit':z,'fold':r['fold'],'reference_id':rid}
            for t in [t for t in p['tasks'] if t['map_id']==r['id']]:
                if not m['valid'] or m['unresolved']:
                    measurements['sonnet'][t['id']]={'valid':False,'grade':'U','map_unresolved':True};continue
                q=req('grade',t['id'],grade_prompt(r,t,m['map']),256);raw=anthropic(q)
                if rank==0:costs['grade'].append(raw.get('cost',provider.reserve({'max_tokens':256,'messages':[{'role':'user','content':q['prompt']}]},'claude-sonnet-5-5')))
                result=rubric.grade_result(raw.get('text',''),t['source'],len(m['map']['required'])) if raw_ok(raw) else {'valid':False,'grade':'U'};measurements['sonnet'][t['id']]=result
            save(OUT/'audit-status.json',{'rank':rank,'references_audited':len(map_audits),'source_pairs_audited':len(measurements['sonnet']),'anthropic_spent':json.loads((OUT/'anthropic-budget.json').read_text())['charged_or_reserved']})
    save(OUT/'measurement.remote.json',measurements);save(OUT/'map-audits.remote.json',map_audits)
    save(OUT/'summary.json',{'endpoint_pairs':len(p['tasks']),'primary_records':len(measurements['deepseek']),'secondary_records':len(measurements['sonnet']),'reference_maps':len(maps),'maps_valid':sum(m['valid'] and not m['unresolved'] for m in maps.values()),'map_audits':len(map_audits),'map_audits_passed':sum(m['valid'] for m in map_audits.values()),'controls_passed':sum(c['pass'] for c in controls),'controls_total':len(controls),'deepseek_spent':d.spent,'anthropic_spent':json.loads((OUT/'anthropic-budget.json').read_text())['charged_or_reserved'],'primary_labels_replaced':False,'reserved_questions_opened':False})
    print((OUT/'summary.json').read_text())


if __name__=='__main__':
    assert os.environ.get('SLURM_JOB_ID')
    {'prepare':prepare,'execute':execute}[sys.argv[1]]()
