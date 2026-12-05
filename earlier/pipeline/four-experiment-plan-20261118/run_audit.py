"""Remote fixed audit; original semantic contract, explicit API transport amendment."""
from study_prompts import prompt as _prompt
import argparse, collections, hashlib, json, os, pathlib, sys
ROOT=pathlib.Path('__COMPLETENESS_ARCHIVE__')
OUT=ROOT/'four-experiment-plan-20261118'
sys.path.insert(0,str(ROOT/'frontier-followup-20261117/code'))
sys.path.insert(0,str(ROOT/'interview-design-20261118'))
from run import Client, parse_json, reserve, provider
from measure_interviews import project
MODELS=['claude-sonnet-5-5','deepseek-flash']
TRANSPORT=_prompt('four-experiment-plan-20261118', 'run_audit.10.10')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):
    with p.open('x') as f: json.dump(v,f,indent=2)
def prepare():
    prep=json.loads((OUT/'preparation-summary.json').read_text()); pairs=[]
    for name,digest in sorted(prep['packet_sha256'].items()):
        p=OUT/'blind-packets'/name; assert sha(p)==digest
        pairs.extend(json.loads(p.read_text())['pairs'])
    private=json.loads((OUT/'private-pair-map.json').read_text()); idx={r['id']:r for r in private}
    cases=[{'id':p['id'],'question':p['question'],'unit':p['agent_unit']['stance'],'source':p['full_source'],'target':p['reference_position']} for p in pairs]
    examples={}
    for p in cases: examples.setdefault(idx[p['id']]['issue_index'],p)
    controls=[]
    for i,p in sorted(examples.items()):
        for kind,source in [('empty',''),('content_free','Okay.'),('wrong_issue',examples[(i+1)%5]['source'])]:
            ident=hashlib.sha256(('audit-control-v1|'+str(i)+'|'+kind).encode()).hexdigest()[:24]
            cases.append({'id':ident,'question':p['question'],'unit':source,'source':source,'target':p['target']})
            controls.append({'id':ident,'issue_index':i,'kind':kind})
    cases.sort(key=lambda p:p['id'])
    original=ROOT/'matching-validation-20261105-v5/natural-development/effective-rubric.txt'
    txt=original.read_text(); rubric=txt.split(_prompt('four-experiment-plan-20261118', 'run_audit.31.47'))[0]+'\n'+txt[txt.index('Natural development input contract.'):]
    plan={'version':'fixed-300-api-audit-v1','pairs':300,'controls':15,'models':MODELS,'batch_size':10,'max_tokens':5500,
          'rubric':rubric,'transport':TRANSPORT,'rubric_source_sha256':sha(original),'worker_sha256':sha(pathlib.Path(__file__)),
          'projection_sha256':sha(ROOT/'interview-design-20261118/measure_interviews.py'),
          'campaign_limits':{'anthropic':1.35,'deepseek':.7},'no_semantic_retries':True,
          'meaning':'Automated robustness audit, not accuracy against human truth. Unit/source difference is representation sensitivity, not a complete extraction-fidelity test.',
          'wrong_issue_not_automatically_false':True,'selection_frozen_before_new_labels':True}
    write(OUT/'audit-cases.remote.json',cases);write(OUT/'audit-controls.remote.json',controls)
    plan['cases_sha256']=sha(OUT/'audit-cases.remote.json');write(OUT/'audit-freeze.json',plan)
    print(json.dumps({'prepared':len(cases),'pairs':300,'controls':15}))
def run(model):
    plan=json.loads((OUT/'audit-freeze.json').read_text());assert sha(pathlib.Path(__file__))==plan['worker_sha256']
    assert sha(ROOT/'interview-design-20261118/measure_interviews.py')==plan['projection_sha256']
    assert sha(OUT/'audit-cases.remote.json')==plan['cases_sha256']
    cases=json.loads((OUT/'audit-cases.remote.json').read_text()); dest=OUT/'audit-decisions'/model;dest.mkdir(parents=True,exist_ok=True)
    client=Client();spent=0.;states=[]
    for start in range(0,len(cases),10):
        chunk=cases[start:start+10];file=dest/(str(start//10).zfill(2)+'.json')
        if file.exists():
            old=json.loads(file.read_text());spent+=old['cost_or_reserve'];states.append(old['state']);continue
        prompt=plan['rubric']+'\n'+plan['transport']+'\nDATA:\n'+json.dumps(chunk)
        body={'model':model,'max_tokens':plan['max_tokens'],'messages':[{'role':'user','content':prompt}]}
        if provider(model)=='anthropic':body['output_config']={'effort':'low'}
        else:body['thinking']={'type':'disabled'}
        amount=reserve(body,model)
        if spent+amount>plan['campaign_limits'][provider(model)]: states.append('campaign_budget_stop');break
        raw=None;result={'batch':start//10,'model':model}
        try:
            raw=client.call(model,prompt,plan['max_tokens'],'audit:fixed300-v1:'+str(start)+':'+model)
            rows=parse_json(raw['text'])['cases']; ids=[r['id'] for r in rows]
            assert len(ids)==len(set(ids))==len(chunk) and set(ids)=={p['id'] for p in chunk}
            byid={r['id']:r for r in rows};valid=[];invalid=[]
            for p in chunk:
                try:
                    r=byid[p['id']]; projected={field:project(r[field],p[field],p['target']) for field in ['unit','source']}
                    valid.append({'id':p['id'],**projected})
                except (AssertionError,KeyError,TypeError,ValueError) as e:invalid.append({'id':p['id'],'error':type(e).__name__})
            result.update(state='complete' if not invalid else 'partial',decisions=valid,invalid=invalid,original_decisions=rows)
        except Exception as e:
            if isinstance(e,RuntimeError) and 'budget' in str(e).lower():states.append('shared_budget_stop');break
            result.update(state='unresolved',error_type=type(e).__name__)
        result['cost_or_reserve']=raw['cost_upper_usd'] if raw else amount;spent+=result['cost_or_reserve'];write(file,result);states.append(result['state'])
    status={'model':model,'batches':len(list(dest.glob('*.json'))),'expected_batches':32,'states':dict(collections.Counter(states)),'cost_or_reserve':spent}
    (OUT/('status-'+model+'.json')).write_text(json.dumps(status,indent=2));print(json.dumps(status))
def summarize():
    private=json.loads((OUT/'private-pair-map.json').read_text()); controls=json.loads((OUT/'audit-controls.remote.json').read_text())
    summary={'pairs':300,'controls':15,'human_validated':False,'cleared_for_untouched':False,'judges':{}}; labels={}
    for model in MODELS:
        mapped={}; states=collections.Counter()
        for f in (OUT/'audit-decisions'/model).glob('*.json'):
            o=json.loads(f.read_text());states[o['state']]+=1
            for r in o.get('decisions',[]):mapped[r['id']]=r
        labels[model]=mapped; strata=[]
        for s in ['both_positive','disagreement_or_unclear','both_negative']:
            group=[r for r in private if r['stratum']==s]; counts=collections.Counter()
            for p in group:
                if p['id'] not in mapped:counts['missing']+=1;continue
                r=mapped[p['id']];counts['measured']+=1
                for field in ['unit','source']:
                    counts[field+'_full']+=int(r[field]['full']);counts[field+'_unclear']+=int(r[field]['unresolved'])
                counts['unit_source_different']+=int(r['unit']['full']!=r['source']['full'])
            strata.append({'stratum':s,'expected':100,**counts})
        control_counts={}
        for kind in ['empty','content_free','wrong_issue']:
            rs=[mapped[p['id']] for p in controls if p['kind']==kind and p['id'] in mapped]
            control_counts[kind]={'expected':5,'measured':len(rs),'source_full':sum(r['source']['full'] for r in rs),'source_unclear':sum(r['source']['unresolved'] for r in rs)}
        summary['judges'][model]={'batch_states':dict(states),'strata':strata,'controls':control_counts}
    joint={}
    for field in ['unit','source']:
        counts=collections.Counter()
        for p in private:
            a,b=[labels[m].get(p['id']) for m in MODELS]
            if a is None or b is None:counts['missing_one_or_both']+=1;continue
            counts['both_measured']+=1
            if a[field]['unresolved'] or b[field]['unresolved']:counts['unclear_one_or_both']+=1
            elif a[field]['full']==b[field]['full']:counts['agreement']+=1
            else:counts['disagreement']+=1
        joint[field]=dict(counts)
    summary['joint']=joint
    (OUT/'audit-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','summarize']+MODELS);a=p.parse_args()
    assert os.environ.get('SLURM_JOB_ID')
    if a.mode=='prepare':prepare()
    elif a.mode=='summarize':summarize()
    else:run(a.mode)
