"""Durable remote-only DeepSeek stage under the existing shared cumulative ledger."""
from study_prompts import prompt as _prompt
import collections,concurrent.futures,fcntl,hashlib,json,pathlib,sqlite3,urllib.request
API=pathlib.Path('__COMPLETENESS_ARCHIVE__/frontier-followup-20261117')


def save(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2));tmp.replace(path)
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
def reservation(body):return ((len(json.dumps(body).encode())+4096)*.3+body['max_tokens']*1.2)/1e6


class DeepStage:
    def __init__(self,root,cap,plan_hash,tag):
        self.root=root;self.cap=cap;self.tag=tag;self.key=digest([tag,plan_hash]);self.spent=0.
        lp=API/'pilot-budget.json'
        with (API/'provider-budget.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);l=json.loads(lp.read_text());a=l['providers']['deepseek']
            assert self.key not in l['calls'],'No blind stage rerun'
            assert a['charged_or_reserved']+cap<=a['cap'],'Approved cumulative cap cannot fund this stage'
            a['charged_or_reserved']+=cap;l['calls'][self.key]={'entry_type':'budget_group','status':'reserved','reserve_usd':cap,'tag':tag,'subledger':str(root/'requests.sqlite')};save(lp,l)
        self.db=sqlite3.connect(root/'requests.sqlite');self.db.execute('create table requests(id text primary key,state text,amount real,payload text)');self.db.commit()
        self.token=next(s.split('=',1)[1].strip() for s in pathlib.Path('__COMPLETENESS_CREDENTIAL_DIR__/deepseek.env').read_text().splitlines() if s.startswith('DEEPSEEK_API_KEY='))
    def batch(self,requests):
        def network(r,body,held):
            try:
                req=urllib.request.Request('https://api.deepseek.com/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+self.token})
                with urllib.request.urlopen(req,timeout=180) as response:obj=json.load(response)
                u=obj['usage'];cost=(u.get('prompt_tokens',0)*.3+u.get('completion_tokens',0)*1.2)/1e6;assert cost<=held
                raw={'text':obj['choices'][0]['message'].get('content') or '', 'stop':obj['choices'][0]['finish_reason'],'served_model':obj.get('model'),'cost':cost,'raw':obj,'state':'completed'}
                save(self.root/'raw.remote'/(r['id']+'.json'),raw);return r,'completed',cost,raw
            except Exception as e:return r,'network_unresolved',held,{'state':'network_unresolved','error_type':type(e).__name__}
        results={};pending=list(requests)
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            while pending:
                batch=[];deferred=[]
                for r in pending:
                    body={'model':'deepseek-flash','max_tokens':r['max_tokens'],'messages':[{'role':'user','content':r['prompt']}],'thinking':{'type':'disabled'}};held=reservation(body)
                    # Never-issued requests wait while earlier conservative reservations reconcile.
                    if len(batch)>=16 or self.spent+held>self.cap:deferred.append(r);continue
                    self.spent+=held;self.db.execute('insert into requests values(?,?,?,?)',(r['id'],'reserved',held,None));batch.append((r,body,held))
                if not batch:
                    for r in pending:results[r['id']]={'state':'budget_unresolved'}
                    break
                pending=deferred
                self.db.commit()
                for future in concurrent.futures.as_completed([pool.submit(network,*args) for args in batch]):
                    r,state,cost,payload=future.result();held=self.db.execute('select amount from requests where id=?',(r['id'],)).fetchone()[0];self.spent+=cost-held
                    self.db.execute('update requests set state=?,amount=?,payload=? where id=?',(state,cost,json.dumps(payload),r['id']));results[r['id']]=payload
                self.db.commit();save(self.root/'status.json',{'recorded':self.db.execute('select count(*) from requests').fetchone()[0],'expected':len(requests),'charged_or_reserved':self.spent,'stage_cap':self.cap})
        return results
    def close(self):
        self.db.close()
        with (API/'provider-budget.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);l=json.loads((API/'pilot-budget.json').read_text());l['providers']['deepseek']['charged_or_reserved']+=self.spent-self.cap;l['calls'][self.key].update(status='completed',cost_upper_usd=self.spent);save(API/'pilot-budget.json',l)
