"""Fixed second-family checks on single-case validation, no score replacement."""
from study_prompts import prompt as _prompt
import collections, json, os
import measure, validate
from core import parse
from run import Client,reserve,digest
OUT=validate.OUT;MODEL='claude-sonnet-5-5'


def main():
    assert os.environ.get('SLURM_JOB_ID')
    plan=json.loads((OUT/'plan.remote.json').read_text());n=json.loads((OUT/'allocation.json').read_text())['n_per_question'];pool=[]
    for t in plan['tasks']:
        if t['rank']>=n:continue
        p=OUT/'decisions.remote'/(t['id']+'.json')
        if not p.exists():continue
        r=json.loads(p.read_text())
        if type(r.get('value')) is bool:pool.append((t,r['value']))
    chosen=[]
    for i,q in enumerate(sorted(plan['sample'])):
        options=[x for x in pool if x[0]['issue']==q and x[1] is (i%2==0)] or [x for x in pool if x[0]['issue']==q]
        if options:chosen.append(min(options,key=lambda x:digest(['validation-audit',x[0]['id']])))
    while len(chosen)<8:
        desired=sum(v for _,v in chosen)<4;options=[x for x in pool if x not in chosen and x[1] is desired] or [x for x in pool if x not in chosen]
        if not options:break
        chosen.append(min(options,key=lambda x:digest(['validation-audit',x[0]['id']])))
    freeze={'pairs':len(chosen),'cap':.05,'selection':_prompt('rq-development-closure-20261119', 'validate_audit.26.54'),
            'sample_sha256':digest([(t['id'],v) for t,v in chosen]),'labels_replaced':False,'not_accuracy_estimate':True}
    with (OUT/'audit-freeze.json').open('x') as f:json.dump(freeze,f,indent=2)
    spent=0.;results=[]
    for i,(t,old) in enumerate(chosen):
        prompt=validate.RUBRIC+'\nDATA:\n'+json.dumps({'reference':t['reference']['text'],'source_blocks':{str(i):s for i,s in enumerate(validate.blocks(t['source']))}})
        body={'model':MODEL,'max_tokens':128,'messages':[{'role':'user','content':prompt}],'output_config':{'effort':'low'}};amount=reserve(body,MODEL)
        row={'fold':sorted(plan['sample']).index(t['issue']),'primary':old}
        if spent+amount>.05:row.update(state='budget_unresolved');results.append(row);continue
        spent+=amount
        try:
            raw=Client().call(MODEL,prompt,128,'rq-probability-audit-v1:'+str(i));spent+=raw['cost_upper_usd']-amount;r=validate.decision(raw['text'],t['source'])
            row.update(secondary=r['value'],agrees=r['value'] is not None and r['value']==old,state='measured')
        except Exception as e:row.update(state='unresolved',error_type=type(e).__name__)
        results.append(row)
    summary={'pairs':len(chosen),'results':results,'resolved':sum(r.get('secondary') is not None for r in results),'agreed':sum(r.get('agrees',False) for r in results),
             'agreement_table':dict(collections.Counter(str(r['primary'])+'/'+str(r.get('secondary')) for r in results)),'charged_or_reserved':spent,'cap':.05,'population_accuracy_estimate':False,'labels_replaced':False}
    (OUT/'audit-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps({k:v for k,v in summary.items() if k!='results'}))


if __name__=='__main__':main()
