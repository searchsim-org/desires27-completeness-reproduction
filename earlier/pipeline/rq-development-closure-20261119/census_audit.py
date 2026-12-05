"""One hundred independent source/reference checks focused on RQ risks."""
from study_prompts import prompt as _prompt
import collections,json,os,random
import analyze,measure,validate
from run import Client,reserve,digest
ROOT=analyze.OUT;OUT=ROOT/'single-case-census-v1';MODEL='claude-sonnet-5-5';CAP=.5


def main():
    assert os.environ.get('SLURM_JOB_ID');assert json.loads((OUT/'summary.json').read_text())['complete']
    plan=json.loads((ROOT/'plan.remote.json').read_text());tasks={t['task_id']:t for t in plan['tasks']};sources=plan['sources']
    oldsample=json.loads((ROOT/'probability-validation-v1/plan.remote.json').read_text())['sample'];allocation=json.loads((ROOT/'probability-validation-v1/allocation.json').read_text())['n_per_question']
    excluded={q:set(ids[:allocation]) for q,ids in oldsample.items()};oldpairs={(r['task_id'],r['reference_id']) for r in json.loads((ROOT/'audit-selection.remote.json').read_text())}
    labels={tid:json.loads((OUT/'decisions'/(tid+'.json')).read_text())['values'] for tid in tasks}
    risk=collections.defaultdict(set);single_risk=collections.defaultdict(set)
    def low(keys):return {r for k in keys for r,v in labels[sources[k]['task_id']].items() if v is True}
    def witnesses(keys,r):return [sources[k]['task_id'] for k in keys if labels[sources[k]['task_id']].get(r) is True]
    def risk_pair(issue,a,b):
        for r in low(a)^low(b):
            ws=witnesses(a,r) or witnesses(b,r)
            for tid in ws:risk[issue].add((tid,r))
            if len(set(ws))==1:single_risk[issue].add((ws[0],r))
    for cell in plan['generation']['cells']:
        issue,sel=cell['issue'],cell['selector']
        for stage in ['update','final']:
            def keys(cond):return [analyze.key('final',issue,selector=sel,condition=cond)] if stage=='final' else [analyze.key('update',issue,cid,None if cond=='private' else sel,cond) for cid in cell['candidate_ids']]
            for a,b in [('ordinary','private'),('facilitated','ordinary')]:risk_pair(issue,keys(a),keys(b))
    for fold,issue in enumerate(sorted(plan['references'])):
        cs={c['selector']:c for c in plan['generation']['cells'] if c['fold']==fold}
        for other in ['random','top_individual']:risk_pair(issue,[analyze.key('initial',issue,c) for c in cs['complementary']['candidate_ids']],[analyze.key('initial',issue,c) for c in cs[other]['candidate_ids']])
    selected=[];strata=[]
    source_metadata={s['task_id']:s for s in sources.values()}
    for fold,issue in enumerate(sorted(plan['references'])):
        positive=[];negative=[]
        for tid,t in tasks.items():
            if t['issue']!=issue:continue
            for r,v in labels[tid].items():
                if r in excluded[issue] or (tid,r) in oldpairs:continue
                if v is True:positive.append((tid,r))
                elif v is False:negative.append((tid,r))
        ranked=sorted(positive,key=lambda x:(x not in single_risk[issue],x not in risk[issue],digest(['census-effect-audit',*x])))
        assert len(ranked)>=10 and len(negative)>=10
        pos=ranked[:10];rng=random.Random(202611190927+fold);neg=rng.sample(sorted(negative),10)
        for tid,r in pos+neg:
            m=source_metadata[tid]
            selected.append({'task_id':tid,'reference_id':r,'fold':fold,'primary':labels[tid][r],
                'stage':m['stage'],'family':m['family'],'condition':m['identity'].get('condition'),
                'effect_defining':(tid,r) in risk[issue],'single_witness_risk':(tid,r) in single_risk[issue]})
        strata.append({'fold':fold,'negative_population':len(negative),'negative_sample':10,'negative_inclusion_probability':10/len(negative),'positive_effect_enriched':True})
    freeze={'pairs':100,'positive_cases':50,'negative_cases':50,'strata':strata,'cap':CAP,'max_tokens':1024,
        'selection':_prompt('rq-development-closure-20261119', 'census_audit.50.20'),
        'sampling_interpretation':'Negative agreement can be estimated conditionally within the eligible question/frame. Positive checks are effect-enriched, not a precision-rate estimate. Neither is human accuracy.',
        'sample_sha256':digest(selected),'labels_replaced':False,'no_semantic_retries':True}
    with (OUT/'audit-freeze.json').open('x') as f:json.dump(freeze,f,indent=2)
    with (OUT/'audit-selection.remote.json').open('x') as f:json.dump(selected,f,indent=2)
    spent=0.;results=[]
    for i,row in enumerate(selected):
        t=tasks[row['task_id']];ref=next(r for r in t['public']['references'] if r['id']==row['reference_id'])
        prompt=validate.RUBRIC+'\nDATA:\n'+json.dumps({'reference':ref['text'],'source_blocks':{str(i):s for i,s in enumerate(validate.blocks(t['public']['source']))}})
        body={'model':MODEL,'max_tokens':1024,'messages':[{'role':'user','content':prompt}],'output_config':{'effort':'low'}};amount=reserve(body,MODEL)
        result={k:v for k,v in row.items() if k not in ['task_id','reference_id']}
        if spent+amount>CAP:result.update(state='budget_unresolved');results.append(result);continue
        spent+=amount
        try:
            raw=Client().call(MODEL,prompt,1024,'rq-single-case-census-audit-v1:'+str(i));spent+=raw['cost_upper_usd']-amount
            r=validate.decision(raw['text'],t['public']['source']);result.update(state='measured',secondary=r['value'],agrees=r['value'] is not None and r['value']==row['primary'],stop=raw['stop'])
        except Exception as e:result.update(state='unresolved',error_type=type(e).__name__)
        results.append(result);measure.save(OUT/'audit-status.json',{'completed':len(results),'expected':100,'charged_or_reserved':spent,'cap':CAP})
    summary={'pairs':100,'results':results,'resolved':sum(r.get('secondary') is not None for r in results),'agreed':sum(r.get('agrees',False) for r in results),
        'agreement_table':dict(collections.Counter(str(r['primary'])+'/'+str(r.get('secondary')) for r in results)),'charged_or_reserved':spent,'cap':CAP,
        'population_accuracy_estimate':False,'primary_labels_replaced':False,'human_validated':False,'strata':strata}
    measure.save(OUT/'audit-summary.json',summary);print(json.dumps({k:v for k,v in summary.items() if k!='results'}))


if __name__=='__main__':main()
