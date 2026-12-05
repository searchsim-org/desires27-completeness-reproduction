"""Exact random-roster expectations conditional on the frozen incidence bank."""
import json,math,os,statistics
import analyze
ROOT=analyze.OUT;OUT=ROOT/'single-case-census-v1'


def uncovered_probability(n,hits,k):
    return math.comb(n-hits,k)/math.comb(n,k) if n-hits>=k else 0.


def balanced_coverage(q,m,a=5,b=5):
    return 1-uncovered_probability(len(q),sum(q),a)*uncovered_probability(len(m),sum(m),b)


def matched_role_coverage(q,m,a=5,b=5):
    n=len(q);assert len(m)==n and a+b<=n
    dp={(0,0):1}
    for qi,mi in zip(q,m):
        nxt=dict(dp)
        for (i,j),v in dp.items():
            if not qi and i<a:nxt[i+1,j]=nxt.get((i+1,j),0)+v
            if not mi and j<b:nxt[i,j+1]=nxt.get((i,j+1),0)+v
        dp=nxt
    return 1-dp.get((a,b),0)/(math.comb(n,a)*math.comb(n-a,b))


def selection_delta_bounds(bank,selected,qkeys,mkeys,rid):
    def coverage(keys,upper):return [rid in bank[k][upper] for k in keys]
    qlo,mlo=coverage(qkeys,0),coverage(mkeys,0);qhi,mhi=coverage(qkeys,1),coverage(mkeys,1)
    selected=set(selected);known=any(rid in bank[k][0] for k in selected);possible=any(rid in bank[k][1] for k in selected)
    if known:return 1-balanced_coverage(qhi,mhi),1-balanced_coverage(qlo,mlo)
    # Selected OR false forces selected unknowns to zero. Other unknowns can vary.
    qzero=[v and k not in selected for v,k in zip(qhi,qkeys)];mzero=[v and k not in selected for v,k in zip(mhi,mkeys)]
    lower=-balanced_coverage(qzero,mzero);upper=-balanced_coverage(qlo,mlo)
    if possible:
        lower=min(lower,1-balanced_coverage(qhi,mhi));minimum_hit=[]
        for k in selected:
            if rid not in bank[k][1]:continue
            q=list(qlo);m=list(mlo)
            if k in qkeys:q[qkeys.index(k)]=True
            else:m[mkeys.index(k)]=True
            minimum_hit.append(balanced_coverage(q,m))
        upper=max(upper,1-min(minimum_hit))
    return lower,upper


def main():
    assert os.environ.get('SLURM_JOB_ID');assert json.loads((OUT/'summary.json').read_text())['complete']
    plan=json.loads((ROOT/'plan.remote.json').read_text());sources=plan['sources'];bank={}
    for t in plan['tasks']:
        d=json.loads((OUT/'decisions'/(t['task_id']+'.json')).read_text());lo={r for r,v in d['values'].items() if v is True};hi=lo|{r for r,v in d['values'].items() if v is None};bank[t['task_id']]=(lo,hi)
    candidates=sorted({s['identity']['candidate'] for s in sources.values() if s['stage']=='initial'});curves=[];families=[];selection=[]
    for fold,issue in enumerate(sorted(plan['references'])):
        rr=[r['id'] for r in plan['references'][issue]['references']];qkeys=[sources[analyze.key('initial',issue,'qwen:role-'+str(i).zfill(2))]['task_id'] for i in range(16)];mkeys=[sources[analyze.key('initial',issue,'mistral:role-'+str(i).zfill(2))]['task_id'] for i in range(16)]
        for population,keys in [('all',qkeys+mkeys),('qwen',qkeys),('mistral',mkeys)]:
            physical=[s for s in sources.values() if s['stage']=='initial' and s['identity']['issue']==issue and (population=='all' or s['family']==population)]
            for k in [1,2,5,10,16,32]:
                if k>len(keys):continue
                lo=statistics.mean(1-uncovered_probability(len(keys),sum(r in bank[t][0] for t in keys),k) for r in rr)
                hi=statistics.mean(1-uncovered_probability(len(keys),sum(r in bank[t][1] for t in keys),k) for r in rr)
                tokens=k/len(physical)*sum(s['input_tokens']+s['output_tokens'] for s in physical)
                curves.append({'fold':fold,'population':population,'k':k,'lower':lo,'upper':hi,'generation_tokens':tokens})
        for name in ['qwen_only','mistral_only','mixed']:
            values=[]
            for bound in [0,1]:
                vs=[]
                for r in rr:
                    q=[r in bank[t][bound] for t in qkeys];m=[r in bank[t][bound] for t in mkeys]
                    vs.append(matched_role_coverage(q,m) if name=='mixed' else 1-uncovered_probability(16,sum(q if name=='qwen_only' else m),10))
                values.append(statistics.mean(vs))
            families.append({'fold':fold,'population':name,'lower':values[0],'upper':values[1]})
        cell=next(c for c in plan['generation']['cells'] if c['fold']==fold and c['selector']=='complementary');selected=[sources[analyze.key('initial',issue,c)]['task_id'] for c in cell['candidate_ids']]
        vs=[selection_delta_bounds(bank,selected,qkeys,mkeys,r) for r in rr]
        selection.append({'fold':fold,'mean_lower_pp':100*statistics.mean(v[0] for v in vs),'mean_upper_pp':100*statistics.mean(v[1] for v in vs)})
    result={'accumulation':curves,'matched_role_family_supply':families,'selection_minus_balanced_random_expectation':selection,
        'method':'Exact hypergeometric expectations for finite-pool accumulation and balanced sampling; coefficient dynamic program for distinct-role mixed sampling. No new generations, labels or independent replications.',
        'selection_uncertainty':'Exact conditional bounds over shared unknown initial labels, not independently reassigned labels across random rosters.',
        'mathematical_property':'Monotonic expected accumulation follows set inclusion. It is not a novel interaction finding.'}
    (OUT/'exact-expectations.json').write_text(json.dumps(result,indent=2));print(json.dumps({'exact_curves':len(curves),'family_cells':len(families)}))


if __name__=='__main__':main()
