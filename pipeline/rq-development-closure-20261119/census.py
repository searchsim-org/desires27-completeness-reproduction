"""Complete single-case census with one provider reservation and a durable subledger."""
from study_prompts import prompt as _prompt
import concurrent.futures, fcntl, hashlib, json, os, pathlib, sqlite3, threading, time, urllib.request
import analyze, validate
ROOT=analyze.OUT;OUT=ROOT/'single-case-census-v1';API=analyze.BASE.parent/'frontier-followup-20261117'
GROUP_CAP=6.;THREADS=64


def digest(o):return hashlib.sha256(json.dumps(o,sort_keys=True).encode()).hexdigest()
def save(p,o):
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(o,indent=2));tmp.replace(p)


def reservation(body):return ((len(json.dumps(body).encode())+4096)*.3+128*1.2)/1e6
def cost(usage):return (usage.get('prompt_tokens',usage.get('input_tokens',0))*.3+usage.get('completion_tokens',usage.get('output_tokens',0))*1.2)/1e6


def main():
    assert os.environ.get('SLURM_JOB_ID')
    authorization=json.loads((pathlib.Path(__file__).parent/'census-authorization.json').read_text())
    assert authorization['cumulative_caps']=={'deepseek':11,'anthropic':51}
    parent=json.loads((ROOT/'plan.remote.json').read_text());old=ROOT/'probability-validation-v1'
    tasks=[];byid={}
    for t in parent['tasks']:
        for r in t['public']['references']:
            rid=digest(['probability-validation-v1',t['task_id'],r['id']]);row={'id':rid,'task_id':t['task_id'],'issue':t['issue'],'reference':r,'source':t['public']['source']}
            tasks.append(row);byid[rid]=row
    assert len(tasks)==35626
    OUT.mkdir(exist_ok=True);(OUT/'raw.remote').mkdir(exist_ok=True);(OUT/'decisions').mkdir(exist_ok=True)
    freeze_path=OUT/'freeze.json';code_hash=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest();parent_sha=hashlib.sha256((ROOT/'plan.remote.json').read_bytes()).hexdigest()
    if freeze_path.exists():
        freeze=json.loads(freeze_path.read_text());assert freeze['code_sha256']==code_hash and freeze['parent_plan_sha256']==parent_sha
        assert freeze['validation_code_sha256']==hashlib.sha256((pathlib.Path(__file__).parent/'validate.py').read_bytes()).hexdigest()
    else:
        freeze={'date':'2026-11-19','version':'single-case-census-v1','queries':len(tasks),'physical_sources':639,'group_cap':GROUP_CAP,'threads':THREADS,
            'code_sha256':code_hash,'validation_code_sha256':hashlib.sha256((pathlib.Path(__file__).parent/'validate.py').read_bytes()).hexdigest(),
            'parent_plan_sha256':parent_sha,'source_by_reference_census':True,'cached_validation_reused_without_rescoring':True,
            'rule':'Unchanged single-case rubric and indexed contiguous source witness. Unclear remains unknown. No semantic retries.',
            'reservation':'One $6 provider-level reservation, durable per-request subledger, reconcile to charges plus uncertain-network reservations on closure. Peak uncached prices throughout; no billing reconciliation used.',
            'authorization':authorization,'manuscript_modified':False,'overleaf_synced':False,'reserved_questions_opened':False}
        save(freeze_path,freeze);save(OUT/'preparation-summary.json',freeze)
    group_key=digest(['rq-single-case-census-v1',parent_sha])
    with (API/'provider-budget.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);ledger=json.loads((API/'pilot-budget.json').read_text());account=ledger['providers']['deepseek']
        assert account['cap']>=11 and ledger['providers']['anthropic']['cap']>=51
        entry=ledger['calls'].get(group_key)
        if entry is None:
            assert account['charged_or_reserved']+GROUP_CAP<=account['cap']
            account['charged_or_reserved']+=GROUP_CAP;ledger['calls'][group_key]={'entry_type':'budget_group','status':'reserved','reserve_usd':GROUP_CAP,'model':'deepseek-flash',
                'tag':'rq-single-case-census-v1','time':time.time(),'subledger':str(OUT/'requests.sqlite')};save(API/'pilot-budget.json',ledger)
        else:assert entry['status']=='reserved','Completed group must not be run again'
    db=sqlite3.connect(OUT/'requests.sqlite');db.execute('pragma busy_timeout=30000')
    db.executescript('CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY,task_id TEXT,reference_id TEXT,state TEXT,amount REAL,payload TEXT); CREATE TABLE IF NOT EXISTS account(id INTEGER PRIMARY KEY,amount REAL); INSERT OR IGNORE INTO account VALUES(1,0);')
    cached=0
    for t in tasks:
        p=old/'decisions.remote'/(t['id']+'.json')
        if p.exists() and db.execute('select 1 from requests where id=?',(t['id'],)).fetchone() is None:
            db.execute('insert into requests values(?,?,?,?,?,?)',(t['id'],t['task_id'],t['reference']['id'],'cached',0.,p.read_text()));cached+=1
    db.commit()
    # Resume only a saved, completed response; never issue another request for an uncertain call.
    for rid,amount in db.execute("select id,amount from requests where state='reserved'").fetchall():
        p=OUT/'raw.remote'/(rid+'.json')
        if p.exists():
            raw=json.loads(p.read_text());value=validate.decision(raw['text'],byid[rid]['source']);actual=raw['cost_upper_usd'];assert actual<=amount
            db.execute('update requests set state=?,amount=?,payload=? where id=?',('completed',actual,json.dumps(value),rid));db.execute('update account set amount=amount+? where id=1',(actual-amount,))
    db.commit();present={r[0] for r in db.execute('select id from requests')};pending=[t for t in tasks if t['id'] not in present]
    token=None
    for line in pathlib.Path('__COMPLETENESS_CREDENTIAL_DIR__/deepseek.env').read_text().splitlines():
        if line.startswith('DEEPSEEK_API_KEY='):token=line.split('=',1)[1].strip()
    assert token
    def build(t):
        prompt=validate.RUBRIC+'\nDATA:\n'+json.dumps({'reference':t['reference']['text'],'source_blocks':{str(i):s for i,s in enumerate(validate.blocks(t['source']))}})
        return {'model':'deepseek-flash','max_tokens':128,'messages':[{'role':'user','content':prompt}],'thinking':{'type':'disabled'}}
    def network(t,body,amount):
        try:
            request=urllib.request.Request('https://api.deepseek.com/chat/completions',data=json.dumps(body).encode(),headers={'content-type':'application/json','Authorization':'Bearer '+token})
            with urllib.request.urlopen(request,timeout=180) as response:obj=json.load(response)
            text=obj['choices'][0]['message'].get('content') or '';actual=cost(obj['usage']);assert actual<=amount
            raw={'text':text,'stop':obj['choices'][0]['finish_reason'],'usage':obj['usage'],'served_model':obj.get('model'),'cost_upper_usd':actual,
                 'body_sha256':digest(body),'query_id':t['id'],'raw':obj}
            save(OUT/'raw.remote'/(t['id']+'.json'),raw);r=validate.decision(text,t['source']);r.update(stop=raw['stop'])
            return t,'completed',actual,r
        except Exception as e:return t,'network_unresolved',amount,{'value':None,'error_type':type(e).__name__}
    start=time.monotonic();deadline=start+48*60
    with concurrent.futures.ThreadPoolExecutor(max_workers=THREADS) as pool:
        for offset in range(0,len(pending),THREADS):
            if time.monotonic()>deadline:break
            batch=pending[offset:offset+THREADS];prepared=[(t,build(t)) for t in batch];held=sum(reservation(b) for _,b in prepared)
            spent=db.execute('select amount from account where id=1').fetchone()[0]
            if spent+held>GROUP_CAP:break
            for t,body in prepared:db.execute('insert into requests values(?,?,?,?,?,?)',(t['id'],t['task_id'],t['reference']['id'],'reserved',reservation(body),None))
            db.execute('update account set amount=amount+? where id=1',(held,));db.commit()
            futures=[pool.submit(network,t,body,reservation(body)) for t,body in prepared]
            for f in concurrent.futures.as_completed(futures):
                t,state,actual,payload=f.result();oldamount=db.execute('select amount from requests where id=?',(t['id'],)).fetchone()[0]
                db.execute('update requests set state=?,amount=?,payload=? where id=?',(state,actual,json.dumps(payload),t['id']));db.execute('update account set amount=amount+? where id=1',(actual-oldamount,))
            db.commit();states=dict(db.execute('select state,count(*) from requests group by state').fetchall());spent=db.execute('select amount from account where id=1').fetchone()[0]
            save(OUT/'status.json',{'expected':len(tasks),'recorded':sum(states.values()),'states':states,'charged_or_reserved':spent,'group_cap':GROUP_CAP,'elapsed_seconds':time.monotonic()-start})
    # All consumers wait for this writer to close; no cross-node live SQLite reads.
    records={rid:json.loads(payload) if payload else {'value':None} for rid,payload in db.execute('select id,payload from requests')}
    spent=db.execute('select amount from account where id=1').fetchone()[0];states=dict(db.execute('select state,count(*) from requests group by state').fetchall());db.close()
    for source in parent['tasks']:
        values={}
        for ref in source['public']['references']:
            rid=digest(['probability-validation-v1',source['task_id'],ref['id']]);values[ref['id']]=records.get(rid,{}).get('value')
        save(OUT/'decisions'/(source['task_id']+'.json'),{'state':'measured','values':values,'unresolved':sum(v is None for v in values.values()),'census_version':'single-case-v1'})
    if not (OUT/'plan.remote.json').exists():(OUT/'plan.remote.json').symlink_to(ROOT/'plan.remote.json')
    complete=len(records)==len(tasks)
    if complete:
        with (API/'provider-budget.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);ledger=json.loads((API/'pilot-budget.json').read_text());ledger['providers']['deepseek']['charged_or_reserved']+=spent-GROUP_CAP
            ledger['calls'][group_key].update(status='completed',cost_upper_usd=spent,subledger_closed=True);save(API/'pilot-budget.json',ledger)
    summary={'expected':len(tasks),'recorded':len(records),'complete':complete,'states':states,'unresolved':sum(r.get('value') is None for r in records.values()),
             'new_charged_or_reserved':spent,'group_cap':GROUP_CAP,'global_group_still_reserved':not complete,'raw_processing_remote':True}
    save(OUT/'summary.json',summary);print(json.dumps(summary))


if __name__=='__main__':main()
