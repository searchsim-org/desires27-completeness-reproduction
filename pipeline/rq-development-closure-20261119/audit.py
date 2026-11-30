"""Blinded fixed audit of contrast-relevant positives and negatives; no relabeling."""
from study_prompts import prompt as _prompt
import collections, json, os, pathlib, sys
import measure
from core import parse
from analyze import digest, key
sys.path.insert(1, str(measure.API / 'code'))
from run import Client, reserve
OUT = measure.OUT
MODEL = 'claude-sonnet-5-5'
RUBRIC = _prompt('rq-development-closure-20261119', 'audit.10.9')


def main():
    assert os.environ.get('SLURM_JOB_ID')
    plan=json.loads((OUT/'plan.remote.json').read_text());report=json.loads((OUT/'rq-report.json').read_text());sources=plan['sources'];tasks={t['task_id']:t for t in plan['tasks']}
    labels={}
    for tid,t in tasks.items():
        p=OUT/'decisions'/(tid+'.json')
        if p.exists():labels[tid]=json.loads(p.read_text())['values']
    critical=collections.defaultdict(set)
    def low(keys):
        return set().union(*({r for r,v in labels.get(sources[k]['task_id'],{}).items() if v is True} for k in keys))
    for c in plan['generation']['cells']:
        issue,sel=c['issue'],c['selector']
        for stage in ['update','final']:
            def ks(cond):
                return [key('final',issue,selector=sel,condition=cond)] if stage=='final' else [key('update',issue,cid,None if cond=='private' else sel,cond) for cid in c['candidate_ids']]
            critical[issue]|=low(ks('facilitated'))^low(ks('ordinary'))
    for fold,issue in enumerate(sorted(plan['references'])):
        cs={c['selector']:c for c in plan['generation']['cells'] if c['fold']==fold}
        initial=lambda s:low([key('initial',issue,cid) for cid in cs[s]['candidate_ids']])
        for other in ['random','top_individual']:critical[issue]|=initial('complementary')^initial(other)
    pool=[]
    for tid,t in tasks.items():
        for r in t['public']['references']:
            value=labels.get(tid,{}).get(r['id'])
            if type(value) is bool:pool.append({'task_id':tid,'reference_id':r['id'],'issue':t['issue'],'primary':value,
                'critical':r['id'] in critical[t['issue']], 'rank':digest(['independent-audit',tid,r['id']])})
    def rank(r):return (not r['critical'],r['rank'])
    selected=[]
    for issue in sorted(plan['references']):
        for value in [True,False]:
            options=[r for r in pool if r['issue']==issue and r['primary'] is value]
            if options:selected.append(min(options,key=rank))
    while len(selected)<12:
        positives=sum(r['primary'] for r in selected);desired=positives<6
        options=[r for r in pool if r not in selected and r['primary'] is desired]
        if not options:options=[r for r in pool if r not in selected]
        if not options:break
        selected.append(min(options,key=rank))
    freeze={'pairs':len(selected),'question_count':len({r['issue'] for r in selected}),'primary_positive':sum(r['primary'] for r in selected),
        'selection':'One positive and one negative per question when available; prioritize units affecting frozen selection or interaction contrasts, then hash. Fill to twelve with balanced labels by same rule. Enriched diagnostic, not accuracy estimate.',
        'cap_usd':.08,'labels_replaced':False,'sample_sha256':digest(selected),'rubric':RUBRIC}
    with (OUT/'audit-selection.remote.json').open('x') as f:json.dump(selected,f,indent=2)
    with (OUT/'audit-freeze.json').open('x') as f:json.dump(freeze,f,indent=2)
    spent=0.;results=[];client=Client()
    for i,r in enumerate(selected):
        t=tasks[r['task_id']];ref=next(x for x in t['public']['references'] if x['id']==r['reference_id'])
        prompt=RUBRIC+'\nDATA:\n'+json.dumps({'target':ref['text'],'output':t['public']['source']})
        body={'model':MODEL,'max_tokens':1024,'messages':[{'role':'user','content':prompt}],'output_config':{'effort':'low'}}
        amount=reserve(body,MODEL);result={'fold':sorted(plan['references']).index(r['issue']),'primary':r['primary'],'critical':r['critical']}
        if spent+amount>.08:result.update(state='budget_unresolved');results.append(result);continue
        spent+=amount
        try:
            raw=client.call(MODEL,prompt,1024,'rq-development-audit-v1:'+str(i));spent+=raw['cost_upper_usd']-amount
            obj=parse(raw['text']);assert obj['v'] in ['yes','no','unclear']
            if obj['v']=='yes':assert obj.get('o')=='0' and isinstance(obj.get('q'),str) and obj['q'] and obj['q'] in t['public']['source'];value=True
            elif obj['v']=='no':assert obj.get('o') is None and obj.get('q') is None;value=False
            else:value=None
            result.update(state='measured',secondary=value,agrees=value is not None and value==r['primary'])
        except Exception as e:result.update(state='unresolved',error_type=type(e).__name__)
        results.append(result)
    summary={'pairs':len(selected),'results':results,'agreement_table':dict(collections.Counter(str(r['primary'])+'/'+str(r.get('secondary')) for r in results)),
        'resolved':sum(r.get('secondary') is not None for r in results),'agreed':sum(r.get('agrees',False) for r in results),
        'charged_or_reserved':spent,'cap':.08,'population_accuracy_estimate':False,'primary_labels_replaced':False,'human_validated':False}
    (OUT/'audit-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps({k:v for k,v in summary.items() if k!='results'}))


if __name__=='__main__':main()
