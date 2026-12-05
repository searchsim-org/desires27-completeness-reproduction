"""Authorization-gated independent837-pair census and one fixed blind Opus pass.

No provider caps are changed here. Parent must supply an approved allocation file.
"""
from study_prompts import prompt as _prompt
import collections,concurrent.futures,fcntl,hashlib,json,os,pathlib,sqlite3,statistics,sys,time,urllib.request
from audit_inventory import BASE,GRADED,FINAL,API,DIRECT,OUT as PREP,digest,grade_schema

OUT=BASE/'parallel-rq-closure-v1/full-audit-v1'
AUTH=BASE/'parallel-rq-closure-v1/audit-authorization.json'
CAPS={'claude-sonnet-5-5':3.50,'claude-opus-5-5':1.50}
RATES={'claude-sonnet-5-5':(2.,10.),'claude-opus-5-5':(4.,20.)}
GROUP_CAP=5.;THREADS=6

OPUS=_prompt('parallel-rq-closure-20261120', 'audit_execute.14.5')


def save(path,value):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,indent=2));temp.replace(path)


def source_interval(source,interval):
    if not isinstance(interval,list) or len(interval)!=2:raise ValueError('Invalid source interval')
    a,b=interval;ss=source.splitlines(keepends=True) or ['']
    if type(a) is not int or type(b) is not int or not 0<=a<=b<len(ss):raise ValueError('Invalid source indices')
    quote=''.join(ss[a:b+1])
    if not quote.strip() or quote not in source:raise ValueError('Invalid source witness')
    return quote


def validate_opus(text,source,reference,n):
    sys.path.insert(0,str(BASE/'graded-matching-code-v1'));import rubric
    try:
        d=rubric.obj(text);v=d['v'];rr=d['requirements'];words=rubric.words(reference)
        if v not in ['F','P','A','U'] or not isinstance(rr,list) or len(rr)!=n:raise ValueError('Invalid Opus record')
        if sorted(r['i'] for r in rr)!=list(range(n)) or any(type(r['i']) is not int for r in rr):raise ValueError('Invalid Opus requirement IDs')
        for r in rr:
            if r['state'] not in ['E','P','M','C','U']:raise ValueError('Invalid requirement state')
            if r['state']=='E':r['source_quote']=source_interval(source,r['source'])
            elif r.get('source') is not None:source_interval(source,r['source'])
            span=r.get('missing_ref')
            if span is not None:
                a,b=span
                if type(a) is not int or type(b) is not int or not 0<=a<=b<len(words):raise ValueError('Invalid missing reference span')
                r['missing_reference_quote']=' '.join(words[a:b+1])
        if v=='F':
            d['source_quote']=source_interval(source,d['w']);a,b=d['w']
            if d['problem']!='none' or any(r['state']!='E' or r.get('missing_ref') is not None or not a<=r['source'][0]<=r['source'][1]<=b for r in rr):raise ValueError('Unsupported full judgment')
            bit=1
        elif v in ['P','A']:
            if v=='P' and d.get('w') is not None:d['source_quote']=source_interval(source,d['w'])
            if v=='A' and d.get('w') is not None:raise ValueError('Absent record has whole witness')
            # P/A boundary is not the target here. A nonfull vote must identify
            # material missing/changed content, not merely a label or topic overlap.
            if not any(r['state'] in ['P','M','C'] and r.get('missing_ref') is not None for r in rr):raise ValueError('Nonfull vote lacks material-gap evidence')
            bit=0
        else:bit=None
        return {'valid':True,'grade':v,'full':bit,'record':d}
    except (ValueError,KeyError,TypeError,AssertionError):return {'valid':False,'grade':'U','full':None,'record':None}


def opus_schema():
    pair={'anyOf':[{'type':'null'},{'type':'array','items':{'type':'integer'}}]}
    requirement={'type':'object','properties':{'i':{'type':'integer'},'state':{'type':'string','enum':['E','P','M','C','U']},'source':pair,'missing_ref':pair},'required':['i','state','source','missing_ref'],'additionalProperties':False}
    return {'type':'object','properties':{'v':{'type':'string','enum':['F','P','A','U']},'requirements':{'type':'array','items':requirement},'w':pair,'problem':{'type':'string','enum':['none','action','actor','condition','force','scope','binding','negation','attribution','rationale','unclear','other']}},'required':['v','requirements','w','problem'],'additionalProperties':False}


def full_bit(grade):return 1 if grade=='F' else 0 if grade in ['P','A'] else None


def two_vote_adjudication(votes):
    resolved=[v for v in votes if v is not None]
    if resolved.count(1)>=2:return 1
    if resolved.count(0)>=2:return 0
    return None


class CensusClient:
    def __init__(self,freeze):
        auth=json.loads(AUTH.read_text());assert auth.get('user_approved') is True,'Paid execution has not been approved'
        assert auth.get('stage_caps')=={'sonnet':3.5,'opus':1.5} and auth.get('stage_total')==5.,'Different allocation requires a new explicit protocol'
        self.group=digest(['full-position-audit-v1',freeze['request_sha256']]);lp=API/'pilot-budget.json'
        with (API/'provider-budget.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);ledger=json.loads(lp.read_text());account=ledger['providers']['anthropic']
            approved=auth['cumulative_caps']['anthropic'];assert account['cap']>=approved
            old=ledger['calls'].get(self.group)
            if old is None:
                assert account['charged_or_reserved']+GROUP_CAP<=account['cap']
                account['charged_or_reserved']+=GROUP_CAP;ledger['calls'][self.group]={'status':'reserved','entry_type':'budget_group','reserve_usd':GROUP_CAP,'tag':'full-position-audit-v1','subledger':str(OUT/'requests.sqlite')};save(lp,ledger)
            else:assert old['status']=='reserved','Completed group cannot be requested again'
        self.db=sqlite3.connect(OUT/'requests.sqlite');self.db.execute('create table if not exists requests(id text primary key,model text,state text,amount real,payload text)');self.db.commit()
        self.token=next(line.split('=',1)[1].strip() for line in pathlib.Path('__COMPLETENESS_CREDENTIAL_DIR__/anthropic.env').read_text().splitlines() if line.startswith('ANTHROPIC_API_KEY='))

    def held(self,body):
        i,o=RATES[body['model']];return ((len(json.dumps(body).encode())+4096)*i+body['max_tokens']*o)/1e6

    def totals(self):return dict(self.db.execute('select model,sum(amount) from requests group by model'))

    def batch(self,jobs):
        for rid,state,held in self.db.execute("select id,state,amount from requests where state='reserved'").fetchall():
            raw_path=OUT/'raw.remote'/(rid+'.json')
            if raw_path.exists():
                raw=json.loads(raw_path.read_text());assert raw['cost']<=held
                self.db.execute('update requests set state=?,amount=?,payload=? where id=?',('completed',raw['cost'],json.dumps(raw),rid))
        self.db.commit()
        present={r[0] for r in self.db.execute('select id from requests')};pending=list({j['id']:j for j in jobs if j['id'] not in present}.values())
        def network(j,held):
            try:
                req=urllib.request.Request('https://api.anthropic.com/v1/messages',data=json.dumps(j['body']).encode(),headers={'content-type':'application/json','x-api-key':self.token,'anthropic-version':'2023-06-01'})
                with urllib.request.urlopen(req,timeout=180) as response:raw=json.load(response)
                usage=raw['usage'];i,o=RATES[j['body']['model']];cost=(usage.get('input_tokens',0)*i+usage.get('output_tokens',0)*o)/1e6;assert cost<=held
                value={'text':'\n'.join(c['text'] for c in raw.get('content',[]) if c.get('type')=='text'),'stop':raw.get('stop_reason'),'served_model':raw.get('model'),'cost':cost,'raw':raw,'body_sha256':digest(j['body'])}
                save(OUT/'raw.remote'/(j['id']+'.json'),value);return j,'completed',cost,value
            except Exception as e:return j,'network_unresolved',held,{'error_type':type(e).__name__}
        with concurrent.futures.ThreadPoolExecutor(max_workers=THREADS) as pool:
            for offset in range(0,len(pending),THREADS):
                model_totals=self.totals();work=[]
                for j in pending[offset:offset+THREADS]:
                    model=j['body']['model'];held=self.held(j['body']);current=model_totals.get(model,0.)
                    if current+held>CAPS[model]:
                        self.db.execute('insert into requests values(?,?,?,?,?)',(j['id'],model,'budget_unresolved',0.,json.dumps({'full':None,'grade':'U'})));continue
                    model_totals[model]=current+held;self.db.execute('insert into requests values(?,?,?,?,?)',(j['id'],model,'reserved',held,None));work.append((j,held))
                self.db.commit()
                for future in concurrent.futures.as_completed([pool.submit(network,*w) for w in work]):
                    j,state,cost,payload=future.result();self.db.execute('update requests set state=?,amount=?,payload=? where id=?',(state,cost,json.dumps(payload),j['id']))
                self.db.commit();save(OUT/'status.json',{'recorded_requests':self.db.execute('select count(*) from requests').fetchone()[0],'model_spending':self.totals(),'states':dict(self.db.execute('select state,count(*) from requests group by state'))})
        return {rid:(state,json.loads(payload) if payload else {}) for rid,state,payload in self.db.execute('select id,state,payload from requests')}

    def close(self):
        totals=self.totals();amount=sum(totals.values());self.db.close()
        with (API/'provider-budget.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);lp=API/'pilot-budget.json';ledger=json.loads(lp.read_text());ledger['providers']['anthropic']['charged_or_reserved']+=amount-GROUP_CAP;ledger['calls'][self.group].update(status='completed',cost_upper_usd=amount,model_amounts=totals);save(lp,ledger)
        return totals


def summarize(plan,primary,sonnet,opus):
    rows=[];coverage=[];counts=collections.Counter()
    for mode in ['primary','sonnet','opus_adjudicated','disagreement_only','conservative_all_votes']:
        for fold in range(5):
            refs=collections.defaultdict(dict)
            for r in plan:
                if r['fold']!=fold:continue
                tid=r['task_id'];d=full_bit(primary[tid]['grade']);s=sonnet[tid]['full'];o=opus.get(tid,{}).get('full');vv=[d,s]+([o] if tid in opus else [])
                if mode=='primary':value={d} if d is not None else {0,1}
                elif mode=='sonnet':value={s} if s is not None else {0,1}
                elif mode=='opus_adjudicated':
                    a=two_vote_adjudication(vv);value={a} if a is not None else {0,1}
                elif mode=='disagreement_only':
                    observed={v for v in vv if v is not None};value={0,1} if d is None or len(observed)>1 else {d}
                else:
                    observed={v for v in vv if v is not None};value={0,1} if any(v is None for v in vv) or len(observed)>1 else observed
                refs[r['reference_id']][r['condition']]=(tid,value)
            for cond in ['ordinary','private','direct']:
                a=[pair[cond][1] for pair in refs.values()];coverage.append({'mode':mode,'fold':fold,'condition':cond,'references':len(a),'lower':statistics.mean(min(v) for v in a),'upper':statistics.mean(max(v) for v in a)})
            for left,right in [('ordinary','private'),('ordinary','direct'),('private','direct')]:
                delta=[]
                for pair in refs.values():
                    a,x=pair[left];b,y=pair[right];delta.append((0,0) if a==b else (min(x)-max(y),max(x)-min(y)))
                rows.append({'mode':mode,'comparison':left+'_minus_'+right,'fold':fold,'references':len(delta),'lower_pp':100*statistics.mean(v[0] for v in delta),'upper_pp':100*statistics.mean(v[1] for v in delta)})
    result=[]
    for mode in ['primary','sonnet','opus_adjudicated','disagreement_only','conservative_all_votes']:
        for comparison in ['ordinary_minus_private','ordinary_minus_direct','private_minus_direct']:
            rr=[r for r in rows if r['mode']==mode and r['comparison']==comparison];result.append({'mode':mode,'comparison':comparison,'lower_pp':statistics.mean(r['lower_pp'] for r in rr),'upper_pp':statistics.mean(r['upper_pp'] for r in rr),'folds':rr,'leave_one_question_out_lower_min':min(statistics.mean(v['lower_pp'] for v in rr if v['fold']!=r['fold']) for r in rr),'leave_one_question_out_upper_max':max(statistics.mean(v['upper_pp'] for v in rr if v['fold']!=r['fold']) for r in rr)})
    return result,coverage


def main():
    assert os.environ.get('SLURM_JOB_ID') and sys.platform!='darwin'
    sys.path.insert(0,str(BASE/'graded-matching-code-v1'));import run,rubric,normalize_absent
    assert AUTH.exists(),'No paid execution without parent authorization file'
    requests=json.loads((PREP/'audit-requests.remote.json').read_text());freeze=json.loads((PREP/'audit-freeze.json').read_text());assert len(requests)==837 and digest(requests)==freeze['request_sha256']
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'raw.remote').mkdir(exist_ok=True)
    manifest=json.loads((DIRECT/'audit-manifest.remote.json').read_text());assert hashlib.sha256((DIRECT/'audit-manifest.remote.json').read_bytes()).hexdigest()==freeze['audit_manifest_sha256']
    tasks={t['id']:t for t in manifest['tasks']};reference={r['id']:r for r in manifest['references']};maps=json.loads(pathlib.Path(manifest['maps_path']).read_text());measure=json.loads((FINAL/'measurement.remote.json').read_text());cache={r['task_id']:r for r in json.loads((PREP/'audit-cache.remote.json').read_text())}
    phase=sys.argv[1] if len(sys.argv)>1 else 'sonnet';assert phase in ['sonnet','adjudicate']
    client=CensusClient(freeze);sonnet={};jobs=[]
    for r in requests if phase=='sonnet' else []:
        tid=r['task_id'];hits=cache[tid]['retained_same_criterion']
        if hits:
            hit=hits[0];assert hashlib.sha256(pathlib.Path(hit['raw_path']).read_bytes()).hexdigest()==hit['raw_sha256'];sonnet[tid]={'grade':hit['grade'],'full':full_bit(hit['grade']),'reused':True,'request_key':hit['request_key'],'served_model':hit.get('served_model')};continue
        jobs.append({'id':digest(['sonnet-independent-census',r['body']]),'task_id':tid,'body':r['body']})
    records=client.batch(jobs) if phase=='sonnet' else {}
    for j in jobs:
        state,raw=records[j['id']];tid=j['task_id'];t=tasks[tid];v={'grade':'U','valid':False}
        if state=='completed' and raw.get('stop') not in ['max_tokens','length']:
            v=rubric.grade_result(raw.get('text',''),t['source'],len(maps[t['map_id']]['map']['required']))
            if not v['valid']:v=normalize_absent.normalize(dict(raw,state='measured'),t['source'],len(maps[t['map_id']]['map']['required'])) or v
        sonnet[tid]=dict(v,full=full_bit(v['grade']),reused=False,state=state)
    if phase=='sonnet':
        save(OUT/'sonnet.remote.json',sonnet);save(OUT/'sonnet-status.json',{'status':'complete independent Sonnet census; fixed Opus pass waits for primary direct grades','logical_pairs':837,'retained_prior_votes':sum(v['reused'] for v in sonnet.values()),'new_sonnet_requests':len(jobs),'spending':client.totals(),'group_reservation_still_open':True});client.db.close();print((OUT/'sonnet-status.json').read_text());return
    sonnet=json.loads((OUT/'sonnet.remote.json').read_text());assert len(sonnet)==837
    direct_path=DIRECT/'measurement.remote.json';assert direct_path.exists(),'Do not adjudicate before the independent direct primary pass is complete'
    direct=json.loads(direct_path.read_text());measure['deepseek'].update(direct)
    assert all(r['task_id'] in measure['deepseek'] for r in requests)
    eligible=[]
    for r in requests:
        tid=r['task_id'];d=full_bit(measure['deepseek'][tid]['grade']);s=sonnet[tid]['full']
        if d is None or s is None or d!=s:eligible.append((0 if d is not None and s is not None and d!=s else 1,digest(['fixed-opus-priority',tid]),tid))
    eligible.sort();ojobs=[]
    for priority,rank,tid in eligible:
        t=tasks[tid];ref=reference[t['map_id']];mm=maps[t['map_id']]['map'];prompt=OPUS+'\n'+json.dumps({'question':ref['question'],'reference':ref['reference'],'reference_words':dict(enumerate(rubric.words(ref['reference']))),'requirements':dict(enumerate(r['t'] for r in mm['required'])),'source_blocks':dict(enumerate(t['source'].splitlines(keepends=True) or ['']))})
        body={'model':'claude-opus-5-5','max_tokens':768,'messages':[{'role':'user','content':prompt}],'output_config':{'effort':'low','format':{'type':'json_schema','schema':opus_schema()}}}
        ojobs.append({'id':digest(['fixed-opus-adjudication',body]),'task_id':tid,'body':body,'priority':priority})
    save(OUT/'opus-freeze.remote.json',{'eligible':len(ojobs),'ordered_request_sha256':digest(ojobs),'priority':'Resolved full-status disagreements, then unresolved pairs; immutable hash order. No RQ-sign selection. One call per pair, stage1.50USD.','requests':ojobs})
    records=client.batch(ojobs);opus={}
    for j in ojobs:
        state,raw=records[j['id']];tid=j['task_id'];t=tasks[tid]
        v=validate_opus(raw.get('text',''),t['source'],reference[t['map_id']]['reference'],len(maps[t['map_id']]['map']['required'])) if state=='completed' and raw.get('stop') not in ['max_tokens','length'] else {'valid':False,'grade':'U','full':None,'record':None}
        opus[tid]=dict(v,state=state)
    save(OUT/'opus.remote.json',opus);totals=client.close();effects,coverage=summarize(requests,measure['deepseek'],sonnet,opus)
    sonnet_status=json.loads((OUT/'sonnet-status.json').read_text())
    report={'date':'2026-11-20','target':'Strongest-individual ordinary versus BOTH private revision and direct synthesis; full-position recall','reference_units':279,'paired_source_judgments':837,'same_criterion_votes_reused':sum(v['reused'] for v in sonnet.values()),'new_sonnet_requests':sonnet_status['new_sonnet_requests'],'opus_eligible':len(ojobs),
        'sonnet_grade_table':dict(collections.Counter(measure['deepseek'][tid]['grade']+'/'+v['grade'] for tid,v in sonnet.items())),
        'opus_grades':dict(collections.Counter(v['grade'] for v in opus.values())),'opus_states':dict(collections.Counter(v['state'] for v in opus.values())),
        'effects':effects,'coverage':coverage,'spending':totals,'stage_caps':CAPS,'stage_total':GROUP_CAP,
        'interpretation':['Two resolved agreeing full/nonfull votes define an operational automated annotation, not human truth. Minority contradictions remain visible in the separate sensitivity.',
            _prompt('parallel-rq-closure-20261120', 'audit_execute.217.12'),
            'All original primary and frontier votes preserved; no completed judgment rerun for agreement, no positive-result stopping rule.'],
        'raw_processing_remote':True,'manuscript_modified':False,'overleaf_synced':False,'reserved_questions_opened':False}
    for mode in ['primary','sonnet','opus_adjudicated','disagreement_only','conservative_all_votes']:
        target=[r for r in effects if r['mode']==mode and r['comparison'] in ['ordinary_minus_private','ordinary_minus_direct']]
        report.setdefault('joint_direction_checks',[]).append({'mode':mode,'ordinary_beats_both_controls_under_recorded_ranges':all(r['lower_pp']>0 for r in target),'direction_only_not_confirmatory_acceptance':True})
    save(OUT/'audit-results.json',report);print(json.dumps({'paired_source_judgments':837,'spending':totals,'effects':[{k:v for k,v in r.items() if k!='folds'} for r in effects]}))


if __name__=='__main__':main()
