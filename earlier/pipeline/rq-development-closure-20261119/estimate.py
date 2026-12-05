"""Difference estimates of RQ outcomes using probability-validated reference units."""
import collections, json, math, os, random, statistics
import analyze
from core import states
ROOT=analyze.OUT;OUT=ROOT/'probability-validation-v1'


def difference_estimate(population_x, sample_x, sample_y, N):
    """Known auxiliary mean plus SRS residual mean; conditional finite-frame variance."""
    n=len(sample_x);assert n>=2 and len(sample_y)==n and n<=N
    low=population_x+statistics.mean(y[0]-x for x,y in zip(sample_x,sample_y))
    high=population_x+statistics.mean(y[1]-x for x,y in zip(sample_x,sample_y))
    residual=[y[0]-x for x,y in zip(sample_x,sample_y)]
    exact=all(a==b for a,b in sample_y)
    variance=(1-n/N)*statistics.variance(residual)/n if exact else None
    return {'auxiliary_mean':population_x,'estimate_lower':low,'estimate_upper':high,'estimate':low if exact else None,
            'sampling_variance':variance,'n':n,'N':N,'all_sample_residuals_zero':exact and all(e==0 for e in residual)}


def main():
    assert os.environ.get('SLURM_JOB_ID')
    plan=json.loads((ROOT/'plan.remote.json').read_text());validation=json.loads((OUT/'plan.remote.json').read_text());n=json.loads((OUT/'allocation.json').read_text())['n_per_question']
    sources=plan['sources'];refs=plan['references'];aux={};single={};sample={q:rs[:n] for q,rs in validation['sample'].items()}
    for t in plan['tasks']:
        p=ROOT/'decisions'/(t['task_id']+'.json');r=json.loads(p.read_text()) if p.exists() else {'values':{}}
        aux[t['task_id']]={rid for rid,v in r['values'].items() if v is True};single[t['task_id']]={}
    for t in validation['tasks']:
        if t['rank']>=n:continue
        p=OUT/'decisions.remote'/(t['id']+'.json');v=json.loads(p.read_text()).get('value') if p.exists() else None
        single[t['task_id']][t['reference']['id']]=v
    bank={tid:({r for r,v in ls.items() if v is True},{r for r,v in ls.items() if v is not False}) for tid,ls in single.items()}
    cells={(c['fold'],c['selector']):c for c in plan['generation']['cells']}
    def ids(cell,stage):
        issue,sel=cell['issue'],cell['selector'];I=[sources[analyze.key('initial',issue,cid)]['task_id'] for cid in cell['candidate_ids']]
        if stage=='initial':return I
        if stage in ['direct','single']:return [sources[analyze.key('final',issue,selector=sel,condition=stage)]['task_id']]
        prefix,cond=stage.split('_',1)
        if prefix=='readout':return [sources[analyze.key('final',issue,selector=sel,condition=cond)]['task_id']]
        U=[sources[analyze.key('update',issue,cid,None if cond=='private' else sel,cond)]['task_id'] for cid in cell['candidate_ids']]
        return I+U if prefix=='public' else U
    def estimate(issue,terms):
        allrefs=[r['id'] for r in refs[issue]['references']];selected=sample[issue]
        def xvalue(r):return sum(w*fn(*(int(any(r in aux[k] for k in g)) for g in groups)) for groups,fn,w in terms)
        def yvalue(r):
            lo=hi=0.
            for groups,fn,w in terms:
                vv=[fn(*bits) for bits in states(bank,groups,r)];assert vv
                lo+=w*min(vv);hi+=w*max(vv)
            return lo,hi
        return difference_estimate(statistics.mean(xvalue(r) for r in allrefs),[xvalue(r) for r in selected],[yvalue(r) for r in selected],len(allrefs))
    def macro(rows):
        variances=[r['sampling_variance'] for r in rows];points=[r['estimate'] for r in rows]
        return {'estimate_lower':statistics.mean(r['estimate_lower'] for r in rows),'estimate_upper':statistics.mean(r['estimate_upper'] for r in rows),
            'estimate':statistics.mean(points) if all(v is not None for v in points) else None,
            'reference_sampling_se':math.sqrt(sum(variances))/len(rows) if all(v is not None for v in variances) else None,
            'all_residuals_zero':all(r['all_sample_residuals_zero'] for r in rows),
            'leave_one_issue_out_min':min(statistics.mean(v for j,v in enumerate(points) if j!=i) for i in range(len(points))) if all(v is not None for v in points) else None,
            'leave_one_issue_out_max':max(statistics.mean(v for j,v in enumerate(points) if j!=i) for i in range(len(points))) if all(v is not None for v in points) else None,'folds':rows}
    coverage=[]
    for (fold,sel),cell in cells.items():
        for stage in ['initial','update_private','update_ordinary','update_facilitated','public_private','public_ordinary','public_facilitated','readout_private','readout_ordinary','readout_facilitated','direct','single']:
            coverage.append({'fold':fold,'selector':sel,'stage':stage,**estimate(cell['issue'],[( [ids(cell,stage)],lambda a:a,1.)])})
    comparisons=[];base=json.loads((ROOT/'rq-report.json').read_text())
    for item in base['comparisons']:
        left,right=item['comparison'].split('_minus_',1);rows=[]
        for old in item['folds']:
            fold=old['fold'];cell=cells[fold,item['selector']];issue=cell['issue']
            if left.startswith('selection_'):
                stage=left.removeprefix('selection_');groups=[ids(cell,stage),ids(cells[fold,right],stage)];fn=lambda a,b:a-b
            elif right.endswith('_initial_retention'):
                cond=right.removesuffix('_initial_retention');groups=[ids(cell,'initial'),ids(cell,left),ids(cell,'readout_'+cond)];fn=lambda i,a,b:i*(a-b)
            elif right.endswith('_initially_absent'):
                cond=right.removesuffix('_initially_absent');groups=[ids(cell,'initial'),ids(cell,left),ids(cell,'readout_'+cond)];fn=lambda i,a,b:(1-i)*(a-b)
            else:
                stage=left.split('_',1)[0];rstage=right if right in ['direct','single'] else stage+'_'+right;groups=[ids(cell,left),ids(cell,rstage)];fn=lambda a,b:a-b
            rows.append({'fold':fold,**estimate(issue,[(groups,fn,1.)])})
        comparisons.append({'selector':item['selector'],'comparison':item['comparison'],**macro(rows)})
    coverage_summary=[]
    for sel in ['random','top_individual','complementary']:
        for stage in sorted({r['stage'] for r in coverage}):
            coverage_summary.append({'selector':sel,'stage':stage,**macro([r for r in coverage if r['selector']==sel and r['stage']==stage])})
    flows=[];peer=[]
    for (fold,sel),cell in cells.items():
        issue=cell['issue'];I=ids(cell,'initial')
        for cond in ['private','ordinary','facilitated']:
            U=ids(cell,'update_'+cond);F=ids(cell,'readout_'+cond)
            for name,fn in [('update_new',lambda i,u,f:(1-i)*u),('update_initial_lost',lambda i,u,f:i*(1-u)),('readout_initial_retained',lambda i,u,f:i*f),
                            ('readout_initial_lost',lambda i,u,f:i*(1-f)),('public_new_retained',lambda i,u,f:(1-i)*u*f),('public_new_dropped',lambda i,u,f:(1-i)*u*(1-f)),
                            ('readout_only',lambda i,u,f:(1-i)*(1-u)*f)]:
                flows.append({'fold':fold,'selector':sel,'condition':cond,'metric':name,**estimate(issue,[([I,U,F],fn,1.)])})
        for cond,other in [('ordinary','private'),('facilitated','private'),('facilitated','ordinary')]:
            terms=[]
            for ci,cid in enumerate(cell['candidate_ids']):
                a=sources[analyze.key('update',issue,cid,None if cond=='private' else sel,cond)]['task_id'];b=sources[analyze.key('update',issue,cid,None if other=='private' else sel,other)]['task_id']
                terms.append(([[I[ci]],I[:ci]+I[ci+1:],[a],[b]],lambda own,peer,a,b:(1-own)*peer*(a-b),1/len(I)))
            peer.append({'fold':fold,'selector':sel,'comparison':cond+'_minus_'+other,**estimate(issue,terms)})
    # Equal-size, matched-role family supplies with the original fixed draw schedule.
    family=[];accum=[];candidates=sorted({s['identity']['candidate'] for s in sources.values() if s['stage']=='initial'})
    for fold,issue in enumerate(sorted(refs)):
        rng=random.Random(20262118+fold);terms=collections.defaultdict(list)
        for _ in range(200):
            roles=rng.sample(range(16),10);half=set(rng.sample(roles,5))
            rosters={'qwen_only':['qwen:role-'+str(i).zfill(2) for i in roles],'mistral_only':['mistral:role-'+str(i).zfill(2) for i in roles],
                'mixed':[('qwen' if i in half else 'mistral')+':role-'+str(i).zfill(2) for i in roles]}
            for name,roster in rosters.items():terms[name].append(([[sources[analyze.key('initial',issue,c)]['task_id'] for c in roster]],lambda a:a,1/200))
        for name,tt in terms.items():family.append({'fold':fold,'population':name,**estimate(issue,tt)})
        for other in ['qwen_only','mistral_only']:
            tt=[]
            for a,b in zip(terms['mixed'],terms[other]):tt.append(([a[0][0],b[0][0]],lambda a,b:a-b,1/200))
            family.append({'fold':fold,'population':'mixed_minus_'+other,**estimate(issue,tt)})
        rng=random.Random(20261119+fold);terms=collections.defaultdict(list);pools={'all':candidates,'qwen':[c for c in candidates if c.startswith('qwen:')],'mistral':[c for c in candidates if c.startswith('mistral:')]}
        for _ in range(200):
            for name,pool in pools.items():
                order=rng.sample(pool,len(pool))
                for k in [1,2,5,10,16,32]:
                    if k<=len(pool):terms[name,k].append(([[sources[analyze.key('initial',issue,c)]['task_id'] for c in order[:k]]],lambda a:a,1/200))
        for (name,k),tt in terms.items():accum.append({'fold':fold,'population':name,'k':k,**estimate(issue,tt)})
    result={'coverage':coverage_summary,'comparisons':comparisons,'flow_rows':flows,'peer_reexpression_rows':peer,'family_rows':family,'accumulation_rows':accum,
        'n_references_per_question':n,'questions':5,'estimator':'Known full-frame auxiliary mean + SRSWOR mean residual measured at reference/set outcome level. Fixed auxiliary predictor; no fitted regression coefficient.',
        'uncertainty':'Reference-sampling SE conditional on five fixed questions and the single-case algorithmic measure; not topic-population uncertainty or human accuracy. Unknown label ranges separate. Zero estimated residual variance does not rule out rare errors.',
        'estimates_not_clipped':True,'component_scores_computed':False,'reserved_questions_opened':False,'manuscript_modified':False,'overleaf_synced':False}
    (OUT/'rq-estimates.json').write_text(json.dumps(result,indent=2));print(json.dumps({'comparisons':len(comparisons),'coverage_summaries':len(coverage_summary),'sample_per_question':n}))


if __name__=='__main__':main()
