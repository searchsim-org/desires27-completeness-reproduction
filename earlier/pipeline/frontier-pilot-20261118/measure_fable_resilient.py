"""Remote-only fixed diagnostic pilot; no manuscript or existing experiment mutation."""
from study_prompts import prompt as _prompt
import concurrent.futures as cf
import fcntl, hashlib, json, os, pathlib, sys, time, urllib.request, urllib.error

ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__/frontier-followup-20261117')
RATES={'claude-sonnet-5-5':(2,10),'claude-opus-5-5':(4,20),'claude-fable-5-2':(8,40),'deepseek-flash':(.3,1.2)}
MODELS=list(RATES)
ROLES=['teacher','nurse','farmer','small business owner','social worker','engineer','lawyer','economist','artist','public administrator']
FINAL=_prompt('frontier-pilot-20261118', 'measure_fable_resilient.9.6')
BRANCHES={'private':'Reconsider your own contribution. Develop or revise its positions and reasons.', 'ordinary':_prompt('frontier-pilot-20261118', 'measure_fable_resilient.10.113'), 'preserve':_prompt('frontier-pilot-20261118', 'measure_fable_resilient.10.247')}

def digest(o): return hashlib.sha256(json.dumps(o,sort_keys=True).encode()).hexdigest()
def write(p,o):
    tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(o,indent=2));tmp.replace(p)
def provider(model):return 'anthropic' if model.startswith('claude') else 'deepseek'
def reserve(body,model):
    i,o=RATES[model]
    return ((len(json.dumps(body).encode())+4096)*i+body['max_tokens']*o)/1e6

class Client:
    def __init__(self):
        ROOT.mkdir(exist_ok=True);(ROOT/'calls').mkdir(exist_ok=True)
        self.ledger=ROOT/'pilot-budget.json'
        if not self.ledger.exists():
            pre=json.loads((ROOT/'preflight-ledger.json').read_text())
            write(self.ledger,{'providers':{k:pre[k] for k in ['anthropic','deepseek']},'calls':{}})
    def call(self,model,prompt,cap,tag):
        body={'model':model,'max_tokens':cap,'messages':[{'role':'user','content':prompt}]}
        prov=provider(model)
        if prov=='anthropic': body['output_config']={'effort':'low'}
        else: body['thinking']={'type':'disabled'}
        key=digest([tag,body]); raw=ROOT/'calls'/(key+'.json'); amount=reserve(body,model)
        with (ROOT/'provider-budget.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);state=json.loads(self.ledger.read_text())
            old=state['calls'].get(key)
            if old:
                if old['status']!='completed':raise RuntimeError('Unresolved existing request; no blind retry')
                return json.loads(raw.read_text())
            s=state['providers'][prov]
            # Leave funding for independent measurement; generation does not consume entire cap.
            limit=min(s['cap'],42 if prov=='anthropic' and tag.startswith('gen:') else s['cap'])
            if s['charged_or_reserved']+amount>limit:raise RuntimeError('Provider budget reservation refused')
            s['charged_or_reserved']+=amount
            state['calls'][key]={'status':'reserved','reserve_usd':amount,'tag':tag,'model':model,'time':time.time()}
            write(self.ledger,state)
        token=None
        for line in (pathlib.Path('__COMPLETENESS_CREDENTIAL_DIR__')/(prov+'.env')).read_text().splitlines():
            if line.startswith(prov.upper()+'_API_KEY='):token=line.split('=',1)[1].strip()
        if not token:raise RuntimeError('Missing remote credential')
        headers={'content-type':'application/json'}
        if prov=='anthropic':
            url='https://api.anthropic.com/v1/messages';headers.update({'x-api-key':token,'anthropic-version':'2023-06-01'})
        else:
            url='https://api.deepseek.com/chat/completions';headers['Authorization']='Bearer '+token
        try:
            with urllib.request.urlopen(urllib.request.Request(url,data=json.dumps(body).encode(),headers=headers),timeout=180) as r:obj=json.load(r)
            if prov=='anthropic':
                text='\n'.join(b['text'] for b in obj.get('content',[]) if b.get('type')=='text');stop=obj.get('stop_reason')
            else:text=obj['choices'][0]['message'].get('content') or '';stop=obj['choices'][0]['finish_reason']
            usage=obj['usage'];it=usage.get('input_tokens',usage.get('prompt_tokens',0));ot=usage.get('output_tokens',usage.get('completion_tokens',0))
            cost=(it*RATES[model][0]+ot*RATES[model][1])/1e6
            result={'text':text,'stop':stop,'usage':usage,'model':model,'served_model':obj.get('model'),'cost_upper_usd':cost,'prompt':prompt,'tag':tag,'raw':obj}
            with raw.open('x') as f:json.dump(result,f)
            with (ROOT/'provider-budget.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX);state=json.loads(self.ledger.read_text())
                state['providers'][prov]['charged_or_reserved']+=cost-amount
                state['calls'][key].update(status='completed',cost_upper_usd=cost,stop=stop);write(self.ledger,state)
            if cost>amount:raise RuntimeError('Reservation exceeded; stop and audit')
            return result
        except Exception as e:
            # Reserve survives uncertain failures. No transport or semantic retry.
            with (ROOT/'failures.jsonl').open('a') as f:f.write(json.dumps({'request':key,'error_type':type(e).__name__,'http_status':getattr(e,'code',None)})+'\n')
            raise

def pool_text(results):return '\n\n'.join('Contribution '+str(i+1)+':\n'+r['text'] for i,r in enumerate(results))
def generate(client,case,model):
    q=case['question']; cid=case['id']; out=ROOT/'generations'/(cid+'-'+model+'.json');out.parent.mkdir(exist_ok=True)
    if out.exists():return
    def agent(i,extra,stage):
        prompt=_prompt('frontier-pilot-20261118', 'measure_fable_resilient.80.15')+q+'\nYour role: '+ROLES[i]+_prompt('frontier-pilot-20261118', 'measure_fable_resilient.80.143')+extra+_prompt('frontier-pilot-20261118', 'measure_fable_resilient.80.186')
        return client.call(model,prompt,1024,'gen:'+cid+':'+model+':'+stage+':'+str(i))
    with cf.ThreadPoolExecutor(max_workers=4) as ex:initial=list(ex.map(lambda i:agent(i,_prompt('frontier-pilot-20261118', 'measure_fable_resilient.82.89'),'initial'),range(10)))
    sets={'initial':initial};finals={}
    for branch,instruction in BRANCHES.items():
        def update(i):
            supplied=pool_text([initial[i]]) if branch=='private' else pool_text(initial)
            return agent(i,instruction+'\nInitial contributions:\n'+supplied,branch)
        with cf.ThreadPoolExecutor(max_workers=4) as ex:updated=list(ex.map(update,range(10)))
        sets[branch]=updated
        finals[branch]=client.call(model,'Question: '+q+'\n'+FINAL+'\nContributions:\n'+pool_text(updated),2048,'gen:'+cid+':'+model+':final:'+branch)
    finals['direct']=client.call(model,'Question: '+q+'\n'+FINAL+'\nContributions:\n'+pool_text(initial),2048,'gen:'+cid+':'+model+':final:direct')
    finals['single']=client.call(model,'Question: '+q+_prompt('frontier-pilot-20261118', 'measure_fable_resilient.92.54')+', '.join(ROLES)+'. In one response, represent multiple distinct positions and their supporting reasons. Preserve disagreements and qualifications, without forcing consensus. Write at most 600 words.',2048,'gen:'+cid+':'+model+':final:single')
    write(out,{'case_id':cid,'model':model,'sets':sets,'finals':finals,'repetition':0,'generation_references_visible':False})
    print(json.dumps({'generation_complete':cid,'model':model}),flush=True)

def parse_json(text):
    t=text.strip()
    if t.startswith('```'):t=t.split('\n',1)[1].rsplit('```',1)[0].strip()
    return json.loads(t)
def measure(client,case,model):
    src=ROOT/'generations'/(case['id']+'-'+model+'.json')
    if not src.exists():return
    gen=json.loads(src.read_text());sets={k:v for k,v in gen['sets'].items()};sets.update({'final_'+k:[v] for k,v in gen['finals'].items()})
    refs=case['references']
    for stage,outputs in sets.items():
        if stage not in ['initial','final_private','final_preserve']:continue
        witnesses={str(i):r['text'] for i,r in enumerate(outputs)}
        for judge in ['claude-fable-5-2']:
            out=ROOT/'measurements'/(case['id']+'-'+model+'-'+stage+'-'+judge+'.json');out.parent.mkdir(exist_ok=True)
            status_file=ROOT/'measurement-status'/out.name
            if out.exists() or status_file.exists():continue
            prompt=_prompt('frontier-pilot-20261118', 'measure_fable_resilient.112.19')+case['question']+'\nReferences: '+json.dumps(refs)+'\nOutputs: '+json.dumps(witnesses)
            try:
                response=client.call(judge,prompt,8192,'judge:'+case['id']+':'+model+':'+stage+':'+judge)
                rows=parse_json(response['text'])['decisions'];expected={r['id'] for r in refs}
                if len(rows)!=len(expected) or {r['id'] for r in rows}!=expected:raise ValueError('Missing/duplicate judgment; raw preserved')
                for r in rows:
                    if r['status'] not in ['full','partial','absent','unclear']:raise ValueError('Unknown status')
                    if r['status']=='full':
                        if r['output_id'] not in witnesses or not r['quote'] or r['quote'] not in witnesses[r['output_id']]:raise ValueError('Invalid exact witness; raw preserved')
                write(out,{'case_id':case['id'],'dataset':case['dataset'],'model':model,'stage':stage,'judge':judge,'decisions':rows,'instrument':'new full-source position-only diagnostic; not existing validated v5','raw_response_digest':digest(response)})
            except (ValueError,KeyError,TypeError,RuntimeError) as error:
                if isinstance(error,RuntimeError) and 'Unresolved existing request' not in str(error):raise
                status_file.parent.mkdir(exist_ok=True)
                write(status_file,{'eligible_complete_frame':False,'error_type':type(error).__name__,'raw_preserved':True,'semantic_retry':False,'missing_is_not_negative':True})
    print(json.dumps({'measurement_complete':case['id'],'model':model}),flush=True)

def aggregate(cases):
    rows=[];errors=[]
    for c in cases:
      for m in MODELS:
        stages={}
        for stage in ['initial','private','ordinary','preserve']+['final_'+x for x in ['private','ordinary','preserve','direct','single']]:
          votes=[]
          for j in ['deepseek-flash','claude-sonnet-5-5']:
            p=ROOT/'measurements'/(c['id']+'-'+m+'-'+stage+'-'+j+'.json')
            if not p.exists():break
            votes.append({r['id'] for r in json.loads(p.read_text())['decisions'] if r['status']=='full'})
          if len(votes)==2:stages[stage]=votes
        if len(stages)!=9:continue
        n=len(c['references']);initial=stages['initial'][0]&stages['initial'][1]
        for stage,v in stages.items():
          accepted=v[0]&v[1];rows.append({'dataset':c['dataset'],'case_id':c['id'],'model':m,'stage':stage,'references':n,'both_full':len(accepted),'either_full':len(v[0]|v[1]),'deepseek_full':len(v[0]),'sonnet_full':len(v[1]),'recall_both':len(accepted)/n,'gained_from_initial':len(accepted-initial),'lost_from_initial':len(initial-accepted),'retained_from_initial':len(initial&accepted)})
    write(ROOT/'aggregate.json',{'status':'diagnostic automated measurements; no new instrument accuracy claim','rows':rows,'expected_rows':len(cases)*len(MODELS)*9,'repetitions':1,'independent_units':'questions; agents dependent','no_population_generalization':True})
    print(json.dumps({'aggregate_rows':len(rows),'expected_rows':len(cases)*len(MODELS)*9}),flush=True)

if __name__=='__main__':
    if sys.platform=='darwin' or not os.environ.get('SLURM_JOB_ID'):raise RuntimeError('Remote Slurm allocation required')
    cases=json.loads((ROOT/'pilot-cases.json').read_text())
    freeze=json.loads((ROOT/'pilot-freeze.json').read_text())
    if digest(cases)!=freeze['case_bank_sha256']:raise RuntimeError('Frozen case bank changed')
    for name,expected in freeze['code_sha256'].items():
        if hashlib.sha256(pathlib.Path(__file__).with_name(name).read_bytes()).hexdigest()!=expected:raise RuntimeError('Frozen code changed')
    client=Client()
    for c in cases:
        for m in MODELS:generate(client,c,m)
    for c in cases:
        for m in MODELS:measure(client,c,m)
    aggregate(cases)
